from datetime import datetime, timezone
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.models import Document, ExtractedFact, ShipmentCreate, SourceReference
from app.modules.vachan_amendments.repository import PostgresVachanRepository, module_metadata
from app.modules.vachan_amendments.router import create_vachan_router
from app.modules.vachan_amendments.schemas import (
    ExtractionResponse,
    VersionMetadataInput,
)
from app.modules.vachan_amendments.service import VachanService
from app.persistence import PostgresRepository, metadata
from app.storage import DocumentStorageError
from tests.modules.vachan_amendments.helpers import make_shipment


class FakeStorage:
    def __init__(self, *, fail_upload=False):
        self.objects: dict[str, bytes] = {}
        self.fail_upload = fail_upload

    def check_connection(self):
        return True

    def upload(self, key: str, content: bytes, mime_type: str):
        if self.fail_upload:
            raise DocumentStorageError("private storage unavailable")
        self.objects[key] = content

    def download(self, key: str) -> bytes:
        return self.objects[key]

    def delete(self, key: str):
        self.objects.pop(key, None)


def _postgres_repository(storage: FakeStorage):
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    metadata.create_all(engine)
    module_metadata.create_all(engine)
    repository = PostgresRepository(
        "postgresql+psycopg://test:test@localhost/exportsarthi",
        storage,
        engine=engine,
    )
    return repository, engine


def _document(shipment_id):
    return Document(
        id=uuid4(),
        document_type="purchase_order",
        filename="order.txt",
        mime_type="text/plain",
        processing_status="uploaded",
        uploaded_at=datetime.now(timezone.utc),
    )


def test_sqlalchemy_adapter_persists_original_and_extraction_across_adapter_recreation():
    storage = FakeStorage()
    repository, _engine = _postgres_repository(storage)
    shipment = make_shipment(repository)
    adapter = PostgresVachanRepository(repository)
    content = b"Quantity: 500 cartons"
    document = _document(shipment.id)
    version = VersionMetadataInput()

    stored, duplicate = adapter.upload_document(
        shipment.id,
        document,
        content,
        "a" * 64,
        version,
        "unlinked",
    )
    assert duplicate is False
    started = adapter.begin_processing(stored.id)
    fact = ExtractedFact(
        field_name="quantity",
        proposed_value="500 cartons",
        confidence=0.9,
        verification_status="proposed",
        source=SourceReference(
            document_id=str(stored.id),
            quoted_text="Quantity: 500 cartons",
            start_character=0,
            end_character=len("Quantity: 500 cartons"),
        ),
    )
    result = ExtractionResponse(
        document_id=stored.id,
        status="needs_review",
        facts=[fact],
        attempt_count=started["attempt_count"],
    )
    adapter.complete_processing(
        shipment.id,
        stored.id,
        result,
        [{"text": content.decode(), "page_number": None}],
        content.decode(),
        None,
    )

    restarted_adapter = PostgresVachanRepository(repository)
    persisted_record = restarted_adapter.get_processing_record(stored.id)
    persisted_content = restarted_adapter.get_document_content(stored.id)
    persisted_facts = restarted_adapter.list_extracted_facts(shipment.id)
    repeated, was_duplicate = restarted_adapter.upload_document(
        shipment.id,
        _document(shipment.id),
        content,
        "a" * 64,
        version,
        "unlinked",
    )

    assert persisted_record["processing_status"] == "needs_review"
    assert persisted_record["attempt_count"] == 1
    assert persisted_content == content
    assert persisted_facts[0].source.quoted_text == "Quantity: 500 cartons"
    assert was_duplicate is True
    assert repeated.id == stored.id


def test_storage_failure_leaves_no_document_metadata_or_processing_record():
    storage = FakeStorage(fail_upload=True)
    repository, _engine = _postgres_repository(storage)
    shipment = make_shipment(repository)
    adapter = PostgresVachanRepository(repository)
    service = VachanService(adapter)
    app = FastAPI()
    app.include_router(create_vachan_router(lambda: service), prefix="/api/v1")
    client = TestClient(app)

    response = client.post(
        f"/api/v1/shipments/{shipment.id}/vachan/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("order.txt", b"Quantity: 500 cartons", "text/plain")},
    )

    assert response.status_code == 503
    assert repository.list_documents(shipment.id) == []
    assert storage.objects == {}


def test_email_attachment_names_persist_with_the_document_version():
    storage = FakeStorage()
    repository, _engine = _postgres_repository(storage)
    shipment = make_shipment(repository)
    adapter = PostgresVachanRepository(repository)
    document = _document(shipment.id)
    stored, _ = adapter.upload_document(
        shipment.id,
        document,
        b"Original email",
        "c" * 64,
        VersionMetadataInput(),
        "unlinked",
    )

    adapter.update_email_metadata(
        stored.id,
        {
            "sender": "buyer@example.invalid",
            "received_at": datetime(2026, 6, 10, tzinfo=timezone.utc),
            "message_id": "<revision@example.invalid>",
            "subject": "PO revision",
            "attachment_names": ["po-revised.xlsx"],
        },
    )

    version = adapter.get_version(stored.id)
    assert version is not None
    assert version.sender == "buyer@example.invalid"
    assert version.message_id == "<revision@example.invalid>"
    assert version.attachment_names == ["po-revised.xlsx"]


def test_legacy_canonical_document_is_adopted_and_remains_readable():
    storage = FakeStorage()
    repository, _engine = _postgres_repository(storage)
    shipment = make_shipment(repository)
    adapter = PostgresVachanRepository(repository)
    document = _document(shipment.id)
    content = b"Quantity: 500 cartons"
    repository.add_document_with_content(shipment.id, document, content)
    service = VachanService(adapter)

    documents = service.list_documents(shipment.id)
    history = service.amendment_history(shipment.id)
    extracted = service.extract_document(shipment.id, document.id)

    assert any(item.document.id == document.id for item in documents)
    assert any(item.document_id == document.id for item in history.versions)
    assert adapter.get_document_content(document.id) == content
    assert extracted.candidate_obligations[0].source.quoted_text == "Quantity: 500 cartons"
    assert len(repository.list_obligations(shipment.id)) == 1


def test_database_failure_after_storage_upload_removes_orphaned_object(monkeypatch):
    storage = FakeStorage()
    repository, _engine = _postgres_repository(storage)
    shipment = make_shipment(repository)
    adapter = PostgresVachanRepository(repository)

    def fail_add_document(*_args, **_kwargs):
        raise RuntimeError("metadata insert failure")

    monkeypatch.setattr(repository, "add_document", fail_add_document)
    try:
        adapter.upload_document(
            shipment.id,
            _document(shipment.id),
            b"Quantity: 500 cartons",
            "b" * 64,
            VersionMetadataInput(),
            "unlinked",
        )
    except RuntimeError as exc:
        assert str(exc) == "metadata insert failure"
    else:
        raise AssertionError("Database failure must be propagated")

    assert repository.list_documents(shipment.id) == []
    assert storage.objects == {}
