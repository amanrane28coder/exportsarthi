from datetime import date, datetime, timezone
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.models import (
    Amendment,
    Document,
    Evaluation,
    ExtractedFact,
    FinancialExposure,
    IncentiveSchedule,
    Obligation,
    Shipment,
    SourceReference,
    StatutoryRule,
)
from app.persistence import (
    PersistenceConfigurationError,
    PostgresRepository,
    audit_events,
    build_repository,
    metadata,
    regulatory_sources as regulatory_sources_table,
)
from app.repository import InMemoryRepository
from app.storage import DocumentStorageError, SupabaseDocumentStorage
from app.supabase_smoke_test import run_smoke_test
from app.modules.regulatory_finance.catalog import (
    INITIAL_RODTEP_CONTINUATION_RULE,
    INITIAL_RODTEP_SCHEDULE,
    REGULATORY_SOURCES,
)


class MemoryObjectStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.uploaded_mime_types: dict[str, str] = {}
        self.fail_upload = False

    def check_connection(self) -> bool:
        return True

    def upload(self, key: str, content: bytes, mime_type: str) -> None:
        if self.fail_upload:
            raise DocumentStorageError("fixture upload failure")
        self.objects[key] = content
        self.uploaded_mime_types[key] = mime_type

    def download(self, key: str) -> bytes:
        try:
            return self.objects[key]
        except KeyError as exc:
            raise DocumentStorageError("fixture object missing") from exc

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


def repository_for_test(tmp_path, storage=None):
    database_file = tmp_path / "exportsarthi-test.db"
    engine = create_engine(f"sqlite:///{database_file}")
    metadata.create_all(engine)
    object_storage = storage or MemoryObjectStorage()
    repository = PostgresRepository(
        "postgresql+psycopg://test:test@localhost/exportsarthi",
        object_storage,
        engine=engine,
    )
    return repository, engine, object_storage


def sample_shipment(**overrides):
    values = {
        "id": uuid4(),
        "buyer_name": "Persistent buyer",
        "product_description": "Synthetic garments",
        "destination_country": "UAE",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    values.update(overrides)
    return Shipment(**values)


def test_persistent_repository_restores_module_records_after_restart(tmp_path):
    repository, engine, storage = repository_for_test(tmp_path)
    shipment = sample_shipment(shipment_reference="PERSIST-001")
    repository.create_shipment(shipment)

    document = Document(
        id=uuid4(),
        document_type="purchase_order",
        filename="order.txt",
        mime_type="text/plain",
        processing_status="uploaded",
        uploaded_at=datetime.now(timezone.utc),
    )
    original_bytes = b"Packaging must use export-grade cartons."
    repository.add_document_with_content(shipment.id, document, original_bytes)
    source = SourceReference(
        document_id=str(document.id),
        start_character=0,
        end_character=len(original_bytes.decode()),
        quoted_text=original_bytes.decode(),
    )
    obligation = Obligation(
        obligation_type="packaging",
        requirement=source.quoted_text,
        severity="block",
        source=source,
    )
    repository.add_obligation(shipment.id, obligation)
    fact = ExtractedFact(
        field_name="packaging",
        proposed_value="export-grade cartons",
        confidence=0.8,
        verification_status="proposed",
        source=source,
    )
    repository.add_extracted_fact(shipment.id, fact)
    amendment = Amendment(
        source_document_id=document.id,
        received_at=datetime.now(timezone.utc),
    )
    repository.add_amendment(shipment.id, amendment)
    resolved_amendment = amendment.model_copy(
        update={"resolution_status": "needs_review"}
    )
    repository.update_amendment(
        shipment.id,
        resolved_amendment,
        reviewer_note="Reviewed against the original email.",
    )
    repository.set_feasibility(shipment.id, {
        "status": "feasible",
        "milestones": [],
        "dependencies": [],
        "critical_path": [],
        "assumptions": [],
    })
    rule = StatutoryRule(
        id="persist-test-rule",
        rule_name="Synthetic persistence rule",
        jurisdiction="TEST",
        effective_from=date(2026, 1, 1),
        source_url="https://example.invalid/persistence",
        notification_reference="SYNTHETIC-PERSIST-TEST",
        verified_on=date(2026, 1, 1),
        requirement="Synthetic test-only evidence",
    )
    repository.add_statutory_rule(rule)
    exposure = FinancialExposure(
        shipment_id=shipment.id,
        obligation_id=obligation.id,
        exposure_type="unpriced_risk",
        formula="UNPRICED_RISK",
        source=source,
        verification_status="unverified",
    )
    repository.add_exposure(shipment.id, exposure)
    evaluation = Evaluation(
        shipment_id=shipment.id,
        evaluated_at=datetime.now(timezone.utc),
        ruleset_version="test",
        verdict="needs_review",
    )
    repository.add_evaluation(shipment.id, evaluation)

    database_url = engine.url
    engine.dispose()
    restarted_engine = create_engine(database_url)
    restarted = PostgresRepository(
        "postgresql+psycopg://test:test@localhost/exportsarthi",
        storage,
        engine=restarted_engine,
    )
    assert restarted.get_shipment(shipment.id).shipment_reference == "PERSIST-001"
    assert restarted.list_documents(shipment.id)[0].id == document.id
    assert restarted.get_document_content(document.id) == original_bytes
    assert restarted.list_extracted_facts(shipment.id)[0].id == fact.id
    assert restarted.list_obligations(shipment.id)[0].id == obligation.id
    persisted_amendment = restarted.list_amendments(shipment.id)[0]
    assert persisted_amendment.id == amendment.id
    assert persisted_amendment.resolution_status == "needs_review"
    assert restarted.get_feasibility(shipment.id)["status"] == "feasible"
    assert restarted.list_statutory_rules()[0].id == rule.id
    assert restarted.list_exposures(shipment.id)[0].id == exposure.id
    assert restarted.latest_evaluation(shipment.id).id == evaluation.id
    audit_types = {event.event_type for event in restarted.list_audit_events(shipment.id)}
    assert {"shipment_created", "document_added", "obligation_proposed", "shipment_evaluated"} <= audit_types
    amendment_event = next(
        event
        for event in restarted.list_audit_events(shipment.id)
        if event.event_type == "amendment_resolved"
    )
    assert amendment_event.new_value["reviewer_note"] == (
        "Reviewed against the original email."
    )


def test_database_transaction_rolls_back_related_records_and_audit(tmp_path):
    repository, _, _ = repository_for_test(tmp_path)
    shipment = sample_shipment()
    with pytest.raises(RuntimeError, match="abort transaction"):
        with repository.transaction():
            repository.create_shipment(shipment)
            repository.record_audit_event(shipment.id, "temporary", new_value={"ok": True})
            raise RuntimeError("abort transaction")

    assert repository.get_shipment(shipment.id) is None
    assert repository.list_audit_events(shipment.id) == []


def test_supabase_smoke_test_rolls_back_synthetic_records_and_removes_storage(tmp_path):
    repository, engine, storage = repository_for_test(tmp_path)
    run_smoke_test(repository)

    assert repository.list_shipments() == []
    assert storage.objects == {}
    engine.dispose()


def test_storage_upload_is_removed_when_metadata_transaction_fails(tmp_path):
    repository, engine, storage = repository_for_test(tmp_path)
    shipment = sample_shipment()
    repository.create_shipment(shipment)
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TRIGGER reject_document BEFORE INSERT ON documents "
            "BEGIN SELECT RAISE(ABORT, 'metadata failure'); END"
        ))
    document = Document(
        id=uuid4(),
        document_type="purchase_order",
        filename="order.txt",
        mime_type="text/plain",
        processing_status="uploaded",
        uploaded_at=datetime.now(timezone.utc),
    )

    with pytest.raises(IntegrityError):
        repository.add_document_with_content(shipment.id, document, b"private bytes")

    assert storage.objects == {}
    assert repository.list_documents(shipment.id) == []
    assert all(event.event_type != "document_added" for event in repository.list_audit_events(shipment.id))


def test_storage_failure_does_not_create_document_metadata(tmp_path):
    storage = MemoryObjectStorage()
    storage.fail_upload = True
    repository, _, _ = repository_for_test(tmp_path, storage)
    shipment = sample_shipment()
    repository.create_shipment(shipment)
    document = Document(
        id=uuid4(),
        document_type="purchase_order",
        filename="order.txt",
        mime_type="text/plain",
        processing_status="uploaded",
        uploaded_at=datetime.now(timezone.utc),
    )

    with pytest.raises(DocumentStorageError):
        repository.add_document_with_content(shipment.id, document, b"private bytes")
    assert repository.list_documents(shipment.id) == []


def test_persistent_storage_accepts_spreadsheets_with_generated_object_keys(tmp_path):
    repository, _, storage = repository_for_test(tmp_path)
    shipment = sample_shipment()
    repository.create_shipment(shipment)
    document = Document(
        id=uuid4(),
        document_type="purchase_order",
        filename="../../customer-order.xlsx",
        mime_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        processing_status="uploaded",
        uploaded_at=datetime.now(timezone.utc),
    )

    repository.add_document_with_content(shipment.id, document, b"PK\x03\x04workbook")

    assert repository.list_documents(shipment.id)[0].id == document.id
    assert next(iter(storage.objects)).endswith(".xlsx")
    assert "../../customer-order.xlsx" not in next(iter(storage.objects))


def test_document_processing_status_update_is_persisted_and_audited(tmp_path):
    repository, engine, _ = repository_for_test(tmp_path)
    shipment = sample_shipment()
    repository.create_shipment(shipment)
    document = Document(
        id=uuid4(),
        document_type="purchase_order",
        filename="order.txt",
        mime_type="text/plain",
        processing_status="uploaded",
        uploaded_at=datetime.now(timezone.utc),
    )
    repository.add_document(shipment.id, document)

    updated = repository.update_document_processing_status(
        shipment.id,
        document.id,
        "needs_review",
    )

    assert updated is not None
    assert updated.processing_status == "needs_review"
    assert repository.list_documents(shipment.id)[0].processing_status == "needs_review"
    event = repository.list_audit_events(shipment.id)[-1]
    assert event.event_type == "document_processing_status_changed"
    assert event.previous_value["processing_status"] == "uploaded"
    assert event.new_value["processing_status"] == "needs_review"
    engine.dispose()


def test_repository_factory_keeps_demo_mode_and_rejects_missing_live_credentials(monkeypatch):
    for key in (
        "DEMO_MODE",
        "SUPABASE_DB_URL",
        "SUPABASE_URL",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
    ):
        monkeypatch.delenv(key, raising=False)

    assert isinstance(
        build_repository(Settings(_env_file=None, demo_mode=True)),
        InMemoryRepository,
    )

    with pytest.raises(PersistenceConfigurationError, match="SUPABASE_DB_URL"):
        build_repository(Settings(_env_file=None, demo_mode=False))
    with pytest.raises(PersistenceConfigurationError, match="SUPABASE_URL"):
        build_repository(Settings(
            _env_file=None,
            demo_mode=False,
            supabase_db_url="postgresql://test:test@localhost/db",
        ))
    with pytest.raises(PersistenceConfigurationError, match="SUPABASE_SECRET_KEY"):
        build_repository(Settings(
            _env_file=None,
            demo_mode=False,
            supabase_db_url="postgresql://test:test@localhost/db",
            supabase_url="https://project.supabase.co",
        ))


def test_repository_factory_accepts_current_supabase_secret_key_format():
    repository = build_repository(Settings(
        _env_file=None,
        demo_mode=False,
        supabase_db_url="postgresql://test:test@localhost/db",
        supabase_url="https://project.supabase.co",
        supabase_secret_key="_".join(("sb", "secret", "test-only-not-a-real-credential")),
    ))
    try:
        assert isinstance(repository, PostgresRepository)
        assert isinstance(repository.storage, SupabaseDocumentStorage)
    finally:
        repository.engine.dispose()


class FakeSupabaseBucket:
    def __init__(self, public=False) -> None:
        self.public = public
        self.objects = {}
        self.last_upload_options = None
        self.fail_upload = False

    def upload(self, key, content, file_options=None):
        if self.fail_upload:
            raise RuntimeError("upload denied")
        self.objects[key] = content
        self.last_upload_options = file_options

    def download(self, key):
        return self.objects[key]

    def remove(self, keys):
        for key in keys:
            self.objects.pop(key, None)
        return []


class FakeSupabaseStorageApi:
    def __init__(self, bucket) -> None:
        self.bucket = bucket

    def get_bucket(self, bucket_name):
        return SimpleNamespace(public=self.bucket.public)

    def from_(self, bucket_name):
        return self.bucket


class FakeSupabaseClient:
    def __init__(self, bucket) -> None:
        self.storage = FakeSupabaseStorageApi(bucket)


def test_supabase_storage_uses_private_bucket_and_supports_authorized_backend_reads():
    bucket = FakeSupabaseBucket(public=False)
    storage = SupabaseDocumentStorage(FakeSupabaseClient(bucket), "shipment-documents")

    assert storage.check_connection()
    storage.upload("shipment/document/unique.txt", b"private content", "text/plain")
    assert bucket.last_upload_options == {"content-type": "text/plain", "upsert": "false"}
    assert storage.download("shipment/document/unique.txt") == b"private content"
    storage.delete("shipment/document/unique.txt")
    assert bucket.objects == {}


def test_supabase_storage_rejects_public_bucket_and_surfaces_upload_errors():
    public_bucket = FakeSupabaseBucket(public=True)
    storage = SupabaseDocumentStorage(FakeSupabaseClient(public_bucket), "shipment-documents")
    with pytest.raises(DocumentStorageError, match="private"):
        storage.upload("key.txt", b"content", "text/plain")
    assert public_bucket.objects == {}

    private_bucket = FakeSupabaseBucket(public=False)
    private_bucket.fail_upload = True
    failing_storage = SupabaseDocumentStorage(FakeSupabaseClient(private_bucket), "shipment-documents")
    with pytest.raises(DocumentStorageError, match="upload failed"):
        failing_storage.upload("key.txt", b"content", "text/plain")


def test_fastapi_persistent_create_read_and_audit_across_repository_restart(tmp_path, monkeypatch):
    import app.main as main

    repository, engine, storage = repository_for_test(tmp_path)
    monkeypatch.setattr(main, "repository", repository)
    client = TestClient(main.app)
    response = client.post("/api/v1/shipments", json={
        "shipment_reference": "API-PERSIST-001",
        "buyer_name": "API buyer",
        "product_description": "textile",
        "destination_country": "UAE",
    })
    assert response.status_code == 201
    shipment_id = response.json()["id"]

    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("purchase-order.txt", b"Private source text.", "text/plain")},
    )
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]

    database_url = engine.url
    engine.dispose()
    restarted_engine = create_engine(database_url)
    restarted = PostgresRepository(
        "postgresql+psycopg://test:test@localhost/exportsarthi",
        storage,
        engine=restarted_engine,
    )
    monkeypatch.setattr(main, "repository", restarted)
    fetched = client.get(f"/api/v1/shipments/{shipment_id}")
    assert fetched.status_code == 200
    assert fetched.json()["shipment_reference"] == "API-PERSIST-001"
    workspace = client.get(f"/api/v1/shipments/{shipment_id}/workspace")
    assert workspace.status_code == 200
    assert workspace.json()["documents"][0]["id"] == document_id
    assert restarted.get_document_content(UUID(document_id)) == b"Private source text."
    extracted = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract"
    )
    assert extracted.status_code == 200
    other_shipment = client.post("/api/v1/shipments", json={
        "buyer_name": "Other buyer",
        "product_description": "textile",
        "destination_country": "UAE",
    })
    cross_shipment_access = client.post(
        f"/api/v1/shipments/{other_shipment.json()['id']}/documents/{document_id}/extract"
    )
    assert cross_shipment_access.status_code == 404
    events = client.get(f"/api/v1/shipments/{shipment_id}/audit-events")
    assert events.status_code == 200
    event_types = {item["event_type"] for item in events.json()["items"]}
    assert {"shipment_created", "document_added"} <= event_types


def test_fastapi_returns_storage_failure_without_persisting_document(tmp_path, monkeypatch):
    import app.main as main

    storage = MemoryObjectStorage()
    storage.fail_upload = True
    repository, _, _ = repository_for_test(tmp_path, storage)
    shipment = sample_shipment()
    repository.create_shipment(shipment)
    monkeypatch.setattr(main, "repository", repository)
    client = TestClient(main.app)

    response = client.post(
        f"/api/v1/shipments/{shipment.id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("purchase-order.txt", b"Private source text.", "text/plain")},
    )

    assert response.status_code == 503
    assert response.json()["detail"]["error"] == "document_storage_unavailable"
    assert repository.list_documents(shipment.id) == []


def test_api_multi_record_update_rolls_back_if_evaluation_write_fails(tmp_path, monkeypatch):
    import app.main as main

    repository, _, _ = repository_for_test(tmp_path)
    shipment = sample_shipment(buyer_name="Before")
    repository.create_shipment(shipment)

    def fail_evaluation(shipment_id, evaluation):
        raise RuntimeError("evaluation persistence failed")

    monkeypatch.setattr(repository, "add_evaluation", fail_evaluation)
    monkeypatch.setattr(main, "repository", repository)
    client = TestClient(main.app)

    with pytest.raises(RuntimeError, match="evaluation persistence failed"):
        client.patch(
            f"/api/v1/shipments/{shipment.id}",
            json={"buyer_name": "After"},
        )

    assert repository.get_shipment(shipment.id).buyer_name == "Before"
    assert all(
        event.event_type != "shipment_updated"
        for event in repository.list_audit_events(shipment.id)
    )


def test_persistent_regulatory_catalogue_and_review_events_survive_restart(tmp_path):
    repository, engine, _ = repository_for_test(tmp_path)
    rule = INITIAL_RODTEP_CONTINUATION_RULE.model_copy(deep=True)
    schedule = INITIAL_RODTEP_SCHEDULE.model_copy(deep=True)
    source = REGULATORY_SOURCES[0]

    repository.add_statutory_rule(rule)
    repository.add_incentive_schedule(schedule)
    with engine.begin() as connection:
        connection.execute(
            regulatory_sources_table.insert().values(
                id=source.id,
                source_json=source.model_dump(mode="json"),
            )
        )

    approved_schedule = IncentiveSchedule.model_validate({
        **schedule.model_dump(mode="python"),
        "source_status": "verified",
        "review_status": "approved",
        "reviewer_id": "reviewer-1",
        "reviewer_note": "Primary source checked.",
    })
    repository.update_incentive_schedule(approved_schedule)

    restarted = PostgresRepository(
        "postgresql+psycopg://test:test@localhost/exportsarthi",
        MemoryObjectStorage(),
        engine=engine,
    )
    restored_rule = restarted.get_statutory_rule(rule.id)
    restored_schedule = next(
        item for item in restarted.list_incentive_schedules() if item.id == schedule.id
    )
    restored_sources = restarted.list_regulatory_sources()

    assert restored_rule is not None
    assert restored_rule.review_status == "proposed"
    assert restored_rule.publication_date == rule.publication_date
    assert restored_schedule.review_status == "approved"
    assert restored_schedule.reviewer_id == "reviewer-1"
    assert restored_sources[0].id == source.id
    with engine.connect() as connection:
        events = connection.execute(
            select(audit_events.c.event_type).where(
                audit_events.c.event_type.in_([
                    "statutory_rule_updated",
                    "incentive_schedule_imported",
                    "incentive_schedule_reviewed",
                ])
            )
        ).scalars().all()
    assert set(events) == {
        "statutory_rule_updated",
        "incentive_schedule_imported",
        "incentive_schedule_reviewed",
    }
    engine.dispose()
