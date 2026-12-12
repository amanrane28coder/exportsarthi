import copy
import hashlib
import logging
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Iterator, Protocol
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    Uuid,
    UniqueConstraint,
    insert,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB

from app.models import Amendment, Document, ExtractedFact, Obligation, SourceReference
from app.repository import InMemoryRepository, Repository
from app.storage import DocumentStorageError
from app.modules.vachan_amendments.schemas import (
    AmendmentDecisionRecord,
    DocumentVersion,
    ExtractionResponse,
    VersionMetadataInput,
)


logger = logging.getLogger(__name__)
module_metadata = MetaData()
_json_type = JSONB().with_variant(JSON(), "sqlite")

processing_records = Table(
    "vachan_processing_records",
    module_metadata,
    Column("document_id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), nullable=False),
    Column("content_sha256", String(64), nullable=False),
    Column("processing_status", String(32), nullable=False),
    Column("parser_version", String(32), nullable=False),
    Column("attempt_count", Integer, nullable=False, default=0),
    Column("full_text", Text, nullable=False, default=""),
    Column("source_segments", _json_type, nullable=False),
    Column("extraction_json", _json_type),
    Column("error_detail", Text),
    Column("storage_reference", Text, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
    UniqueConstraint("shipment_id", "content_sha256", name="vachan_content_idempotency"),
)

document_versions = Table(
    "vachan_document_versions",
    module_metadata,
    Column("document_id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), nullable=False),
    Column("document_type", String(64), nullable=False),
    Column("predecessor_document_id", Uuid(as_uuid=True)),
    Column("attachment_of_document_id", Uuid(as_uuid=True)),
    Column("sender", String(320)),
    Column("attachment_names", _json_type, nullable=False, default=list),
    Column("received_at", DateTime(timezone=True), nullable=False),
    Column("received_at_source", String(16), nullable=False),
    Column("message_id", String(512)),
    Column("subject", Text),
    Column("relationship_status", String(16), nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
)

amendment_decisions = Table(
    "vachan_amendment_decisions",
    module_metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), nullable=False),
    Column("amendment_id", Uuid(as_uuid=True), nullable=False),
    Column("decision", String(32), nullable=False),
    Column("reviewer_note", Text),
    Column("actor", String(128), nullable=False),
    Column("decided_at", DateTime(timezone=True), nullable=False),
)


class ProcessingAlreadyActive(RuntimeError):
    pass


class VachanRepository(Protocol):
    def transaction(self) -> Iterator[None]: ...
    def get_shipment(self, shipment_id: UUID): ...
    def list_documents(self, shipment_id: UUID) -> list[Document]: ...
    def set_document_processing_status(
        self,
        shipment_id: UUID,
        document_id: UUID,
        status: str,
    ) -> Document | None: ...
    def upload_document(
        self,
        shipment_id: UUID,
        document: Document,
        content: bytes,
        content_sha256: str,
        version: VersionMetadataInput,
        relationship_status: str,
    ) -> tuple[Document, bool]: ...
    def adopt_existing_document(
        self,
        shipment_id: UUID,
        document: Document,
        content_sha256: str,
        cached_result: ExtractionResponse | None,
    ) -> None: ...
    def get_document_content(self, document_id: UUID) -> bytes | None: ...
    def get_processing_record(self, document_id: UUID) -> dict[str, Any] | None: ...
    def begin_processing(self, document_id: UUID) -> dict[str, Any]: ...
    def complete_processing(
        self,
        shipment_id: UUID,
        document_id: UUID,
        result: ExtractionResponse,
        segments: list[dict[str, Any]],
        full_text: str,
        amendment: Amendment | None,
    ) -> None: ...
    def fail_processing(self, shipment_id: UUID, document_id: UUID, detail: str) -> None: ...
    def list_extracted_facts(self, shipment_id: UUID) -> list[ExtractedFact]: ...
    def list_obligations(self, shipment_id: UUID) -> list[Obligation]: ...
    def update_obligation(self, shipment_id: UUID, obligation_id: UUID, decision: str, note: str | None): ...
    def set_obligation_status(self, shipment_id: UUID, obligation_id: UUID, status: str): ...
    def list_amendments(self, shipment_id: UUID) -> list[Amendment]: ...
    def get_amendment(self, shipment_id: UUID, amendment_id: UUID) -> Amendment | None: ...
    def update_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment: ...
    def record_decision(self, record: AmendmentDecisionRecord) -> None: ...
    def list_decisions(self, shipment_id: UUID) -> list[AmendmentDecisionRecord]: ...
    def list_versions(self, shipment_id: UUID) -> list[DocumentVersion]: ...
    def get_version(self, document_id: UUID) -> DocumentVersion | None: ...
    def update_email_metadata(self, document_id: UUID, email_metadata: dict[str, Any]) -> None: ...


class InMemoryVachanRepository:
    def __init__(self, repository: InMemoryRepository) -> None:
        self.repository = repository
        self._lock = threading.RLock()
        self._processing: dict[UUID, dict[str, Any]] = {}
        self._idempotency: dict[tuple[UUID, str], UUID] = {}
        self._versions: dict[UUID, DocumentVersion] = {}
        self._decisions: list[AmendmentDecisionRecord] = []

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self._lock:
            snapshot = copy.deepcopy(
                (self._processing, self._idempotency, self._versions, self._decisions)
            )
            try:
                with self.repository.transaction():
                    yield
            except BaseException:
                (
                    self._processing,
                    self._idempotency,
                    self._versions,
                    self._decisions,
                ) = snapshot
                raise

    def get_shipment(self, shipment_id: UUID):
        return self.repository.get_shipment(shipment_id)

    def list_documents(self, shipment_id: UUID) -> list[Document]:
        return self.repository.list_documents(shipment_id)

    def set_document_processing_status(
        self,
        shipment_id: UUID,
        document_id: UUID,
        status: str,
    ) -> Document | None:
        documents = self.repository.documents.get(shipment_id, [])
        for index, document in enumerate(documents):
            if document.id == document_id:
                updated = document.model_copy(update={"processing_status": status})
                documents[index] = updated
                self.repository.record_audit_event(
                    shipment_id,
                    "document_processing_status_changed",
                    previous_value={
                        "document_id": str(document_id),
                        "processing_status": document.processing_status,
                    },
                    new_value={
                        "document_id": str(document_id),
                        "processing_status": status,
                    },
                )
                return updated
        return None

    def upload_document(
        self,
        shipment_id: UUID,
        document: Document,
        content: bytes,
        content_sha256: str,
        version: VersionMetadataInput,
        relationship_status: str,
    ) -> tuple[Document, bool]:
        with self.transaction():
            existing_id = self._idempotency.get((shipment_id, content_sha256))
            if existing_id:
                existing = next(
                    (item for item in self.repository.list_documents(shipment_id) if item.id == existing_id),
                    None,
                )
                if existing is not None:
                    return existing, True
            self.repository.add_document_with_content(shipment_id, document, content)
            now = datetime.now(timezone.utc)
            received_at = version.received_at or document.uploaded_at
            self._processing[document.id] = {
                "document_id": document.id,
                "shipment_id": shipment_id,
                "content_sha256": content_sha256,
                "processing_status": "uploaded",
                "parser_version": "vachan-1",
                "attempt_count": 0,
                "full_text": "",
                "source_segments": [],
                "extraction_json": None,
                "error_detail": None,
                "storage_reference": None,
                "created_at": now,
                "updated_at": now,
            }
            self._idempotency[(shipment_id, content_sha256)] = document.id
            self._versions[document.id] = DocumentVersion(
                document_id=document.id,
                shipment_id=shipment_id,
                document_type=document.document_type,
                predecessor_document_id=version.predecessor_document_id,
                attachment_of_document_id=version.attachment_of_document_id,
                attachment_names=[],
                sender=version.sender,
                received_at=received_at,
                received_at_source=(
                    "user_input" if version.received_at is not None else "upload_time"
                ),
                relationship_status=relationship_status,
                created_at=now,
            )
            self.repository.record_audit_event(
                shipment_id,
                "vachan_document_version_recorded",
                new_value=self._versions[document.id].model_dump(mode="json"),
            )
        return document, False

    def adopt_existing_document(
        self,
        shipment_id: UUID,
        document: Document,
        content_sha256: str,
        cached_result: ExtractionResponse | None,
    ) -> None:
        with self.transaction():
            if document.id in self._processing:
                return
            now = datetime.now(timezone.utc)
            status = cached_result.status if cached_result else "uploaded"
            self._processing[document.id] = {
                "document_id": document.id,
                "shipment_id": shipment_id,
                "content_sha256": content_sha256,
                "processing_status": status,
                "parser_version": "vachan-1",
                "attempt_count": 0,
                "full_text": "",
                "source_segments": [],
                "extraction_json": (
                    cached_result.model_dump(mode="json") if cached_result else None
                ),
                "error_detail": None,
                "storage_reference": None,
                "created_at": now,
                "updated_at": now,
            }
            self._idempotency.setdefault((shipment_id, content_sha256), document.id)
            self._versions[document.id] = DocumentVersion(
                document_id=document.id,
                shipment_id=shipment_id,
                document_type=document.document_type,
                received_at=document.uploaded_at,
                received_at_source="upload_time",
                relationship_status="unlinked",
                created_at=now,
            )
            self.repository.record_audit_event(
                shipment_id,
                "vachan_legacy_document_adopted",
                new_value={
                    "document_id": str(document.id),
                    "processing_status": status,
                    "relationship_status": "unlinked",
                },
            )

    def get_document_content(self, document_id: UUID) -> bytes | None:
        return self.repository.get_document_content(document_id)

    def get_processing_record(self, document_id: UUID) -> dict[str, Any] | None:
        with self._lock:
            record = self._processing.get(document_id)
            return copy.deepcopy(record) if record is not None else None

    def begin_processing(self, document_id: UUID) -> dict[str, Any]:
        with self.transaction():
            record = self._processing.get(document_id)
            if record is None:
                raise KeyError("Document processing record does not exist")
            if record["processing_status"] == "processing":
                raise ProcessingAlreadyActive("Document extraction is already in progress")
            if record["processing_status"] in {"extracted", "needs_review", "unsupported_format"}:
                return copy.deepcopy(record)
            record["processing_status"] = "processing"
            record["attempt_count"] += 1
            record["error_detail"] = None
            record["updated_at"] = datetime.now(timezone.utc)
            self.set_document_processing_status(
                record["shipment_id"],
                document_id,
                "processing",
            )
            self.repository.record_audit_event(
                record["shipment_id"],
                "vachan_extraction_started",
                new_value={"document_id": str(document_id), "attempt_count": record["attempt_count"]},
            )
            return copy.deepcopy(record)

    def complete_processing(
        self,
        shipment_id: UUID,
        document_id: UUID,
        result: ExtractionResponse,
        segments: list[dict[str, Any]],
        full_text: str,
        amendment: Amendment | None,
    ) -> None:
        with self.transaction():
            record = self._processing[document_id]
            for fact in result.facts:
                self.repository.add_extracted_fact(shipment_id, fact)
            for obligation in result.candidate_obligations:
                self.repository.add_obligation(shipment_id, obligation)
            if amendment is not None:
                self.repository.add_amendment(shipment_id, amendment)
            record.update(
                {
                    "processing_status": result.status,
                    "full_text": full_text,
                    "source_segments": segments,
                    "extraction_json": result.model_dump(mode="json"),
                    "error_detail": None,
                    "updated_at": datetime.now(timezone.utc),
                }
            )
            self.set_document_processing_status(
                shipment_id,
                document_id,
                result.status,
            )

    def fail_processing(self, shipment_id: UUID, document_id: UUID, detail: str) -> None:
        with self.transaction():
            record = self._processing[document_id]
            record.update(
                {
                    "processing_status": "failed",
                    "error_detail": detail,
                    "updated_at": datetime.now(timezone.utc),
                }
            )
            self.set_document_processing_status(shipment_id, document_id, "failed")
            self.repository.record_audit_event(
                shipment_id,
                "vachan_extraction_failed",
                new_value={"document_id": str(document_id), "error": detail},
            )

    def list_extracted_facts(self, shipment_id: UUID) -> list[ExtractedFact]:
        return self.repository.list_extracted_facts(shipment_id)

    def list_obligations(self, shipment_id: UUID) -> list[Obligation]:
        return self.repository.list_obligations(shipment_id)

    def update_obligation(self, shipment_id: UUID, obligation_id: UUID, decision: str, note: str | None):
        return self.repository.update_obligation(shipment_id, obligation_id, decision, note)

    def set_obligation_status(self, shipment_id: UUID, obligation_id: UUID, status: str):
        return self.repository.set_obligation_status(shipment_id, obligation_id, status)

    def list_amendments(self, shipment_id: UUID) -> list[Amendment]:
        return self.repository.list_amendments(shipment_id)

    def get_amendment(self, shipment_id: UUID, amendment_id: UUID) -> Amendment | None:
        return self.repository.get_amendment(shipment_id, amendment_id)

    def update_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment:
        return self.repository.update_amendment(shipment_id, amendment)

    def record_decision(self, record: AmendmentDecisionRecord) -> None:
        self._decisions.append(record)
        self.repository.record_audit_event(
            record.shipment_id,
            "vachan_amendment_decision_recorded",
            new_value=record.model_dump(mode="json"),
            actor=record.actor,
        )

    def list_decisions(self, shipment_id: UUID) -> list[AmendmentDecisionRecord]:
        return [item for item in self._decisions if item.shipment_id == shipment_id]

    def list_versions(self, shipment_id: UUID) -> list[DocumentVersion]:
        return sorted(
            (item for item in self._versions.values() if item.shipment_id == shipment_id),
            key=lambda item: (item.received_at, item.created_at, str(item.document_id)),
        )

    def get_version(self, document_id: UUID) -> DocumentVersion | None:
        return self._versions.get(document_id)

    def update_email_metadata(self, document_id: UUID, email_metadata: dict[str, Any]) -> None:
        version = self._versions.get(document_id)
        if version is None:
            return
        updated = version.model_copy(
            update={
                "sender": version.sender or email_metadata.get("sender"),
                "attachment_names": email_metadata.get("attachment_names", []),
                "received_at": (
                    email_metadata.get("received_at")
                    if version.received_at_source == "upload_time"
                    and email_metadata.get("received_at")
                    else version.received_at
                ),
                "received_at_source": (
                    "email_header"
                    if version.received_at_source == "upload_time"
                    and email_metadata.get("received_at")
                    else version.received_at_source
                ),
                "message_id": email_metadata.get("message_id"),
                "subject": email_metadata.get("subject"),
            }
        )
        self._versions[document_id] = updated
        self.repository.record_audit_event(
            version.shipment_id,
            "vachan_email_metadata_parsed",
            new_value={
                "document_id": str(document_id),
                "sender": updated.sender,
                "received_at": updated.received_at.isoformat(),
                "message_id": updated.message_id,
                "subject": updated.subject,
                "attachment_names": updated.attachment_names,
            },
        )


class PostgresVachanRepository:
    """Vachan adapter sharing the existing PostgresRepository transaction context."""

    def __init__(self, repository: Any) -> None:
        self.repository = repository
        self.storage = repository.storage
        if repository.engine.dialect.name == "sqlite":
            module_metadata.create_all(repository.engine)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.repository.transaction():
            yield

    @contextmanager
    def _connection(self, *, write: bool = False):
        # The existing repository context makes these table writes atomic with canonical records.
        with self.repository._connection(write=write) as connection:
            yield connection

    def get_shipment(self, shipment_id: UUID):
        return self.repository.get_shipment(shipment_id)

    def list_documents(self, shipment_id: UUID) -> list[Document]:
        return self.repository.list_documents(shipment_id)

    def set_document_processing_status(
        self,
        shipment_id: UUID,
        document_id: UUID,
        status: str,
    ) -> Document | None:
        from app.persistence import documents as canonical_documents

        with self._connection(write=True) as connection:
            row = connection.execute(
                select(canonical_documents.c.processing_status).where(
                    canonical_documents.c.shipment_id == shipment_id,
                    canonical_documents.c.id == document_id,
                )
            ).first()
            if row is None:
                return None
            previous_status = row[0]
            connection.execute(
                update(canonical_documents)
                .where(
                    canonical_documents.c.shipment_id == shipment_id,
                    canonical_documents.c.id == document_id,
                )
                .values(processing_status=status)
            )
            self.repository.record_audit_event(
                shipment_id,
                "document_processing_status_changed",
                previous_value={
                    "document_id": str(document_id),
                    "processing_status": previous_status,
                },
                new_value={
                    "document_id": str(document_id),
                    "processing_status": status,
                },
            )
        return next(
            (item for item in self.repository.list_documents(shipment_id) if item.id == document_id),
            None,
        )

    @staticmethod
    def _row_to_record(row: Any) -> dict[str, Any]:
        result = dict(row)
        return result

    def upload_document(
        self,
        shipment_id: UUID,
        document: Document,
        content: bytes,
        content_sha256: str,
        version: VersionMetadataInput,
        relationship_status: str,
    ) -> tuple[Document, bool]:
        object_key = str(
            PurePosixPath(
                "vachan",
                str(shipment_id),
                f"{uuid4().hex}{_extension_for_mime(document.mime_type)}",
            )
        )
        with self.transaction():
            with self._connection(write=True) as connection:
                if connection.dialect.name == "postgresql":
                    from sqlalchemy import func, select as sql_select

                    connection.execute(
                        sql_select(
                            func.pg_advisory_xact_lock(
                                func.hashtext(f"{shipment_id}:{content_sha256}")
                            )
                        )
                    )
                existing_row = connection.execute(
                    select(processing_records).where(
                        processing_records.c.shipment_id == shipment_id,
                        processing_records.c.content_sha256 == content_sha256,
                    )
                ).mappings().first()
                if existing_row is not None:
                    existing = next(
                        (
                            item
                            for item in self.repository.list_documents(shipment_id)
                            if item.id == existing_row["document_id"]
                        ),
                        None,
                    )
                    if existing is not None:
                        return existing, True

            self.storage.upload(object_key, content, document.mime_type or "application/octet-stream")
            try:
                with self._connection(write=True) as connection:
                    self.repository.add_document(shipment_id, document)
                    now = datetime.now(timezone.utc)
                    connection.execute(
                        insert(processing_records).values(
                            document_id=document.id,
                            shipment_id=shipment_id,
                            content_sha256=content_sha256,
                            processing_status="uploaded",
                            parser_version="vachan-1",
                            attempt_count=0,
                            full_text="",
                            source_segments=[],
                            extraction_json=None,
                            error_detail=None,
                            storage_reference=object_key,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                    connection.execute(
                        insert(document_versions).values(
                            document_id=document.id,
                            shipment_id=shipment_id,
                            document_type=document.document_type,
                            predecessor_document_id=version.predecessor_document_id,
                            attachment_of_document_id=version.attachment_of_document_id,
                            attachment_names=[],
                            sender=version.sender,
                            received_at=version.received_at or document.uploaded_at,
                            received_at_source=(
                                "user_input" if version.received_at is not None else "upload_time"
                            ),
                            message_id=None,
                            subject=None,
                            relationship_status=relationship_status,
                            created_at=now,
                        )
                    )
                    self.repository.record_audit_event(
                        shipment_id,
                        "vachan_document_version_recorded",
                        new_value={
                            "document_id": str(document.id),
                            "predecessor_document_id": (
                                str(version.predecessor_document_id)
                                if version.predecessor_document_id
                                else None
                            ),
                            "relationship_status": relationship_status,
                        },
                    )
            except Exception:
                try:
                    self.storage.delete(object_key)
                except DocumentStorageError:
                    logger.exception(
                        "Could not remove a Vachan Storage object after metadata persistence failed"
                    )
                raise
        return document, False

    def adopt_existing_document(
        self,
        shipment_id: UUID,
        document: Document,
        content_sha256: str,
        cached_result: ExtractionResponse | None,
    ) -> None:
        with self.transaction():
            with self._connection(write=True) as connection:
                if connection.execute(
                    select(processing_records.c.document_id).where(
                        processing_records.c.document_id == document.id
                    )
                ).first():
                    return

                unique_digest = content_sha256
                duplicate = connection.execute(
                    select(processing_records.c.document_id).where(
                        processing_records.c.shipment_id == shipment_id,
                        processing_records.c.content_sha256 == unique_digest,
                    )
                ).first()
                if duplicate is not None:
                    # Preserve both canonical document IDs under the content-hash uniqueness constraint.
                    unique_digest = hashlib.sha256(
                        f"{content_sha256}:{document.id}".encode("ascii")
                    ).hexdigest()

                now = datetime.now(timezone.utc)
                status = cached_result.status if cached_result else "uploaded"
                connection.execute(
                    insert(processing_records).values(
                        document_id=document.id,
                        shipment_id=shipment_id,
                        content_sha256=unique_digest,
                        processing_status=status,
                        parser_version="vachan-1",
                        attempt_count=0,
                        full_text="",
                        source_segments=[],
                        extraction_json=(
                            cached_result.model_dump(mode="json")
                            if cached_result
                            else None
                        ),
                        error_detail=None,
                        # Empty selects the canonical document Storage reference as the fallback.
                        storage_reference="",
                        created_at=now,
                        updated_at=now,
                    )
                )
                connection.execute(
                    insert(document_versions).values(
                        document_id=document.id,
                        shipment_id=shipment_id,
                        document_type=document.document_type,
                        predecessor_document_id=None,
                        attachment_of_document_id=None,
                        attachment_names=[],
                        sender=None,
                        received_at=document.uploaded_at,
                        received_at_source="upload_time",
                        message_id=None,
                        subject=None,
                        relationship_status="unlinked",
                        created_at=now,
                    )
                )
                self.repository.record_audit_event(
                    shipment_id,
                    "vachan_legacy_document_adopted",
                    new_value={
                        "document_id": str(document.id),
                        "processing_status": status,
                        "relationship_status": "unlinked",
                    },
                )

    def get_document_content(self, document_id: UUID) -> bytes | None:
        with self._connection() as connection:
            row = connection.execute(
                select(processing_records.c.storage_reference).where(
                    processing_records.c.document_id == document_id
                )
            ).first()
        if row and row[0]:
            return self.storage.download(row[0])
        return self.repository.get_document_content(document_id)

    def get_processing_record(self, document_id: UUID) -> dict[str, Any] | None:
        with self._connection() as connection:
            row = connection.execute(
                select(processing_records).where(
                    processing_records.c.document_id == document_id
                )
            ).mappings().first()
        return self._row_to_record(row) if row is not None else None

    def begin_processing(self, document_id: UUID) -> dict[str, Any]:
        with self.transaction():
            with self._connection(write=True) as connection:
                query = select(processing_records).where(
                    processing_records.c.document_id == document_id
                )
                if connection.dialect.name == "postgresql":
                    query = query.with_for_update()
                row = connection.execute(query).mappings().first()
                if row is None:
                    raise KeyError("Document processing record does not exist")
                record = self._row_to_record(row)
                if record["processing_status"] == "processing":
                    raise ProcessingAlreadyActive("Document extraction is already in progress")
                if record["processing_status"] in {
                    "extracted",
                    "needs_review",
                    "unsupported_format",
                }:
                    return record
                attempt_count = record["attempt_count"] + 1
                now = datetime.now(timezone.utc)
                connection.execute(
                    update(processing_records)
                    .where(processing_records.c.document_id == document_id)
                    .values(
                        processing_status="processing",
                        attempt_count=attempt_count,
                        error_detail=None,
                        updated_at=now,
                    )
                )
                self.set_document_processing_status(
                    record["shipment_id"],
                    document_id,
                    "processing",
                )
                self.repository.record_audit_event(
                    record["shipment_id"],
                    "vachan_extraction_started",
                    new_value={"document_id": str(document_id), "attempt_count": attempt_count},
                )
                record.update(
                    {
                        "processing_status": "processing",
                        "attempt_count": attempt_count,
                        "error_detail": None,
                        "updated_at": now,
                    }
                )
                return record

    def complete_processing(
        self,
        shipment_id: UUID,
        document_id: UUID,
        result: ExtractionResponse,
        segments: list[dict[str, Any]],
        full_text: str,
        amendment: Amendment | None,
    ) -> None:
        with self.transaction():
            for fact in result.facts:
                self.repository.add_extracted_fact(shipment_id, fact)
            for obligation in result.candidate_obligations:
                self.repository.add_obligation(shipment_id, obligation)
            if amendment is not None:
                self.repository.add_amendment(shipment_id, amendment)
            with self._connection(write=True) as connection:
                connection.execute(
                    update(processing_records)
                    .where(processing_records.c.document_id == document_id)
                    .values(
                        processing_status=result.status,
                        full_text=full_text,
                        source_segments=segments,
                        extraction_json=result.model_dump(mode="json"),
                        error_detail=None,
                        updated_at=datetime.now(timezone.utc),
                    )
                )
            self.set_document_processing_status(
                shipment_id,
                document_id,
                result.status,
            )

    def fail_processing(self, shipment_id: UUID, document_id: UUID, detail: str) -> None:
        with self.transaction():
            with self._connection(write=True) as connection:
                connection.execute(
                    update(processing_records)
                    .where(processing_records.c.document_id == document_id)
                    .values(
                        processing_status="failed",
                        error_detail=detail,
                        updated_at=datetime.now(timezone.utc),
                    )
                )
            self.set_document_processing_status(shipment_id, document_id, "failed")
            self.repository.record_audit_event(
                shipment_id,
                "vachan_extraction_failed",
                new_value={"document_id": str(document_id), "error": detail},
            )

    def list_extracted_facts(self, shipment_id: UUID) -> list[ExtractedFact]:
        return self.repository.list_extracted_facts(shipment_id)

    def list_obligations(self, shipment_id: UUID) -> list[Obligation]:
        return self.repository.list_obligations(shipment_id)

    def update_obligation(self, shipment_id: UUID, obligation_id: UUID, decision: str, note: str | None):
        return self.repository.update_obligation(shipment_id, obligation_id, decision, note)

    def set_obligation_status(self, shipment_id: UUID, obligation_id: UUID, status: str):
        return self.repository.set_obligation_status(shipment_id, obligation_id, status)

    def list_amendments(self, shipment_id: UUID) -> list[Amendment]:
        return self.repository.list_amendments(shipment_id)

    def get_amendment(self, shipment_id: UUID, amendment_id: UUID) -> Amendment | None:
        return self.repository.get_amendment(shipment_id, amendment_id)

    def update_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment:
        return self.repository.update_amendment(shipment_id, amendment)

    def record_decision(self, record: AmendmentDecisionRecord) -> None:
        with self.transaction():
            with self._connection(write=True) as connection:
                connection.execute(
                    insert(amendment_decisions).values(
                        id=record.id,
                        shipment_id=record.shipment_id,
                        amendment_id=record.amendment_id,
                        decision=record.decision,
                        reviewer_note=record.reviewer_note,
                        actor=record.actor,
                        decided_at=record.decided_at,
                    )
                )
            self.repository.record_audit_event(
                record.shipment_id,
                "vachan_amendment_decision_recorded",
                new_value=record.model_dump(mode="json"),
                actor=record.actor,
            )

    def list_decisions(self, shipment_id: UUID) -> list[AmendmentDecisionRecord]:
        with self._connection() as connection:
            rows = connection.execute(
                select(amendment_decisions)
                .where(amendment_decisions.c.shipment_id == shipment_id)
                .order_by(amendment_decisions.c.decided_at, amendment_decisions.c.id)
            ).mappings().all()
        return [AmendmentDecisionRecord.model_validate(dict(row)) for row in rows]

    def list_versions(self, shipment_id: UUID) -> list[DocumentVersion]:
        with self._connection() as connection:
            rows = connection.execute(
                select(document_versions)
                .where(document_versions.c.shipment_id == shipment_id)
                .order_by(document_versions.c.received_at, document_versions.c.created_at)
            ).mappings().all()
        return [DocumentVersion.model_validate(dict(row)) for row in rows]

    def get_version(self, document_id: UUID) -> DocumentVersion | None:
        with self._connection() as connection:
            row = connection.execute(
                select(document_versions).where(document_versions.c.document_id == document_id)
            ).mappings().first()
        return DocumentVersion.model_validate(dict(row)) if row is not None else None

    def update_email_metadata(self, document_id: UUID, email_metadata: dict[str, Any]) -> None:
        version = self.get_version(document_id)
        if version is None:
            return
        with self._connection(write=True) as connection:
            connection.execute(
                update(document_versions)
                .where(document_versions.c.document_id == document_id)
                .values(
                    sender=version.sender or email_metadata.get("sender"),
                    attachment_names=email_metadata.get("attachment_names", []),
                    received_at=(
                        email_metadata.get("received_at")
                        if version.received_at_source == "upload_time"
                        and email_metadata.get("received_at")
                        else version.received_at
                    ),
                    received_at_source=(
                        "email_header"
                        if version.received_at_source == "upload_time"
                        and email_metadata.get("received_at")
                        else version.received_at_source
                    ),
                    message_id=email_metadata.get("message_id"),
                    subject=email_metadata.get("subject"),
                )
            )
            self.repository.record_audit_event(
                version.shipment_id,
                "vachan_email_metadata_parsed",
                new_value={
                    "document_id": str(document_id),
                    "sender": version.sender or email_metadata.get("sender"),
                    "received_at": (
                        email_metadata.get("received_at") or version.received_at
                    ).isoformat(),
                    "message_id": email_metadata.get("message_id"),
                    "subject": email_metadata.get("subject"),
                    "attachment_names": email_metadata.get("attachment_names", []),
                },
            )


def _extension_for_mime(mime_type: str | None) -> str:
    from app.modules.vachan_amendments.document_parser import MIME_EXTENSIONS

    extension = MIME_EXTENSIONS.get(mime_type or "")
    if extension is None:
        raise ValueError(f"No original-file extension is configured for MIME type {mime_type!r}")
    return extension


def adapt_repository(repository: Repository) -> VachanRepository:
    from app.persistence import PostgresRepository

    if isinstance(repository, InMemoryRepository):
        return InMemoryVachanRepository(repository)
    if isinstance(repository, PostgresRepository):
        return PostgresVachanRepository(repository)
    raise TypeError(
        "Vachan requires the existing InMemoryRepository or PostgresRepository adapter"
    )
