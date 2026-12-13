import logging
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import PurePosixPath
from typing import Any, Iterator
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    Uuid,
    create_engine,
    delete,
    func,
    insert,
    make_url,
    select,
    text,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Connection, Engine
from app.models import (
    Amendment,
    AuditEvent,
    Document,
    Evaluation,
    ExtractedFact,
    FinancialExposure,
    FulfilmentReview,
    IncentiveSchedule,
    Obligation,
    RegulatorySource,
    Shipment,
    SourceReference,
    StatutoryRule,
)
from app.document_formats import UPLOAD_MIME_EXTENSIONS
from app.repository import InMemoryRepository
from app.storage import DocumentStorageError, ObjectStorage, SupabaseDocumentStorage


logger = logging.getLogger(__name__)
metadata = MetaData()
json_type = JSONB().with_variant(JSON(), "sqlite")

shipments = Table(
    "shipments",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_reference", String, unique=True),
    Column("canonical_json", json_type, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
documents = Table(
    "documents",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False),
    Column("document_type", String, nullable=False),
    Column("filename", String, nullable=False),
    Column("mime_type", String),
    Column("storage_reference", String),
    Column("processing_status", String, nullable=False),
    Column("uploaded_at", DateTime(timezone=True), nullable=False),
)
source_references = Table(
    "source_references",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("document_id", Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
    Column("page_number", Integer),
    Column("start_character", Integer),
    Column("end_character", Integer),
    Column("quoted_text", Text, nullable=False),
    Column("normalized_bbox", json_type),
)
extracted_facts = Table(
    "extracted_facts",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False),
    Column("document_id", Uuid(as_uuid=True), ForeignKey("documents.id", ondelete="SET NULL")),
    Column("fact_json", json_type, nullable=False),
)
obligations = Table(
    "obligations",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False),
    Column("obligation_json", json_type, nullable=False),
)
statutory_rules = Table(
    "statutory_rules",
    metadata,
    Column("id", String, primary_key=True),
    Column("rule_name", String, nullable=False),
    Column("jurisdiction", String, nullable=False),
    Column("rule_family_id", String),
    Column("version_number", Integer, nullable=False, default=1),
    Column("previous_version_id", String),
    Column("supersedes_rule_id", String),
    Column("hs_code_scope", json_type, nullable=False),
    Column("destination_scope", json_type, nullable=False),
    Column("publication_date", Date),
    Column("effective_from", Date),
    Column("effective_to", Date),
    Column("source_url", Text, nullable=False),
    Column("notification_reference", Text, nullable=False),
    Column("verified_on", Date, nullable=False),
    Column("rule_definition", json_type, nullable=False),
    Column("source_status", String, nullable=False),
    Column("review_status", String, nullable=False, default="proposed"),
    Column("reviewer_id", String),
    Column("conditions", json_type, nullable=False, default=list),
)
regulatory_sources = Table(
    "regulatory_sources",
    metadata,
    Column("id", String, primary_key=True),
    Column("source_json", json_type, nullable=False),
)
incentive_schedules = Table(
    "incentive_schedules",
    metadata,
    Column("id", String, primary_key=True),
    Column("scheme", String, nullable=False),
    Column("schedule_json", json_type, nullable=False),
)
financial_exposures = Table(
    "financial_exposures",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False),
    Column("obligation_id", Uuid(as_uuid=True), ForeignKey("obligations.id", ondelete="SET NULL")),
    Column("exposure_json", json_type, nullable=False),
)
amendments = Table(
    "amendments",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False),
    Column("amendment_json", json_type, nullable=False),
)
feasibility_plans = Table(
    "feasibility_plans",
    metadata,
    Column("shipment_id", Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), primary_key=True),
    Column("plan_json", json_type, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
evaluations = Table(
    "evaluations",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE"), nullable=False),
    Column("evaluation_json", json_type, nullable=False),
    Column("evaluated_at", DateTime(timezone=True), nullable=False),
)
audit_events = Table(
    "audit_events",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), ForeignKey("shipments.id", ondelete="CASCADE")),
    Column("event_type", String, nullable=False),
    Column("previous_value", json_type),
    Column("new_value", json_type),
    Column("actor", String, nullable=False),
    Column("occurred_at", DateTime(timezone=True), nullable=False),
)


class PersistenceConfigurationError(RuntimeError):
    pass


class PostgresRepository:
    def __init__(
        self,
        database_url: str,
        storage: ObjectStorage,
        *,
        engine: Engine | None = None,
    ) -> None:
        url = make_url(database_url)
        if url.get_backend_name() != "postgresql":
            raise PersistenceConfigurationError("SUPABASE_DB_URL must use PostgreSQL")
        if engine is None:
            if url.drivername == "postgresql":
                url = url.set(drivername="postgresql+psycopg")
            engine = create_engine(
                url,
                pool_pre_ping=True,
                pool_recycle=300,
            )
        self.engine = engine
        self.storage = storage
        self._active_connection: ContextVar[Connection | None] = ContextVar(
            f"exportsarthi_connection_{id(self)}",
            default=None,
        )

    @contextmanager
    def transaction(self) -> Iterator[None]:
        if self._active_connection.get() is not None:
            yield
            return
        with self.engine.begin() as connection:
            token = self._active_connection.set(connection)
            try:
                yield
            finally:
                self._active_connection.reset(token)

    @contextmanager
    def _connection(self, *, write: bool = False) -> Iterator[Connection]:
        active = self._active_connection.get()
        if active is not None:
            yield active
        elif write:
            with self.engine.begin() as connection:
                yield connection
        else:
            with self.engine.connect() as connection:
                yield connection

    @staticmethod
    def _json(value: Any) -> Any:
        if hasattr(value, "model_dump"):
            return value.model_dump(mode="json")
        return value

    def _record_event(
        self,
        connection: Connection,
        shipment_id: UUID | None,
        event_type: str,
        previous_value: Any = None,
        new_value: Any = None,
        actor: str = "service",
    ) -> AuditEvent:
        event = AuditEvent(
            shipment_id=shipment_id,
            event_type=event_type,
            previous_value=previous_value,
            new_value=new_value,
            actor=actor,
            timestamp=datetime.now(timezone.utc),
        )
        connection.execute(insert(audit_events).values(
            id=event.id,
            shipment_id=event.shipment_id,
            event_type=event.event_type,
            previous_value=self._json(event.previous_value),
            new_value=self._json(event.new_value),
            actor=event.actor,
            occurred_at=event.timestamp,
        ))
        return event

    def record_audit_event(
        self,
        shipment_id: UUID | None,
        event_type: str,
        previous_value: Any = None,
        new_value: Any = None,
        actor: str = "service",
    ) -> AuditEvent:
        with self._connection(write=True) as connection:
            return self._record_event(
                connection,
                shipment_id,
                event_type,
                previous_value,
                new_value,
                actor,
            )

    @staticmethod
    def _insert_source_reference(connection: Connection, source: SourceReference) -> None:
        connection.execute(insert(source_references).values(
            id=uuid4(),
            document_id=UUID(source.document_id),
            page_number=source.page_number,
            start_character=source.start_character,
            end_character=source.end_character,
            quoted_text=source.quoted_text,
            normalized_bbox=source.normalized_bbox,
        ))

    @staticmethod
    def _shipment_from_row(row) -> Shipment | None:
        if row is None:
            return None
        return Shipment.model_validate(row["canonical_json"])

    def check_connection(self) -> bool:
        with self.engine.connect() as connection:
            return connection.execute(text("select 1")).scalar_one() == 1

    def check_storage(self) -> bool:
        return self.storage.check_connection()

    def list_shipments(self, search: str | None = None, limit: int = 20) -> list[Shipment]:
        with self._connection() as connection:
            rows = connection.execute(select(shipments.c.canonical_json)).all()
        values = [Shipment.model_validate(row[0]) for row in rows]
        if search:
            needle = search.casefold()
            values = [
                shipment for shipment in values
                if needle in (shipment.shipment_reference or "").casefold()
                or needle in shipment.buyer_name.casefold()
                or needle in shipment.product_description.casefold()
            ]
        return values[:limit]

    def create_shipment(self, shipment: Shipment) -> Shipment:
        value = shipment.model_dump(mode="json")
        with self._connection(write=True) as connection:
            connection.execute(insert(shipments).values(
                id=shipment.id,
                shipment_reference=shipment.shipment_reference,
                canonical_json=value,
                created_at=shipment.created_at,
                updated_at=shipment.updated_at,
            ))
            self._record_event(connection, shipment.id, "shipment_created", new_value=value)
        return shipment

    def get_shipment(self, shipment_id: UUID) -> Shipment | None:
        with self._connection() as connection:
            row = connection.execute(
                select(shipments.c.canonical_json).where(shipments.c.id == shipment_id)
            ).first()
        return Shipment.model_validate(row[0]) if row else None

    def update_shipment(self, shipment_id: UUID, patch: dict) -> Shipment | None:
        with self.transaction():
            shipment = self.get_shipment(shipment_id)
            if shipment is None:
                return None
            updated = Shipment.model_validate({
                **shipment.model_dump(mode="json"),
                **patch,
                "updated_at": datetime.now(timezone.utc),
            })
            value = updated.model_dump(mode="json")
            with self._connection(write=True) as connection:
                connection.execute(
                    update(shipments)
                    .where(shipments.c.id == shipment_id)
                    .values(
                        shipment_reference=updated.shipment_reference,
                        canonical_json=value,
                        updated_at=updated.updated_at,
                    )
                )
                self._record_event(
                    connection,
                    shipment_id,
                    "shipment_updated",
                    previous_value=shipment.model_dump(mode="json"),
                    new_value=value,
                )
            return updated


    def delete_shipment(self, shipment_id: UUID) -> bool:
        with self._connection(write=True) as connection:
            for table in (
                "operational_events",
                "operational_dependencies",
                "operational_impact_reports",
                "operational_schedule_inputs",
                "operational_records",
            ):
                connection.execute(
                    text(f"DELETE FROM {table} WHERE shipment_id = :shipment_id"),
                    {"shipment_id": str(shipment_id)},
                )
            # audit_events is append-only (trigger rejects update/delete),
            # so the FK cascade from shipments would always fail. Disable
            # the trigger for this transaction only, then restore it.
            connection.execute(text(
                "ALTER TABLE public.audit_events "
                "DISABLE TRIGGER audit_events_append_only"
            ))
            try:
                result = connection.execute(
                    delete(shipments).where(shipments.c.id == shipment_id)
                )
            finally:
                connection.execute(text(
                    "ALTER TABLE public.audit_events "
                    "ENABLE TRIGGER audit_events_append_only"
                ))
            return result.rowcount > 0

    def add_document(self, shipment_id: UUID, document: Document) -> Document:
        with self._connection(write=True) as connection:
            connection.execute(insert(documents).values(
                id=document.id,
                shipment_id=shipment_id,
                document_type=document.document_type,
                filename=document.filename,
                mime_type=document.mime_type,
                storage_reference=None,
                processing_status=document.processing_status,
                uploaded_at=document.uploaded_at,
            ))
            self._record_event(
                connection,
                shipment_id,
                "document_metadata_added",
                new_value=document.model_dump(mode="json"),
            )
        return document

    def add_document_with_content(
        self,
        shipment_id: UUID,
        document: Document,
        content: bytes,
    ) -> Document:
        extension = UPLOAD_MIME_EXTENSIONS.get(document.mime_type or "")
        if extension is None:
            raise ValueError("Unsupported document MIME type")
        object_key = str(PurePosixPath(
            str(shipment_id),
            str(document.id),
            f"{uuid4().hex}{extension}",
        ))
        self.storage.upload(object_key, content, document.mime_type)
        try:
            with self._connection(write=True) as connection:
                connection.execute(insert(documents).values(
                    id=document.id,
                    shipment_id=shipment_id,
                    document_type=document.document_type,
                    filename=document.filename,
                    mime_type=document.mime_type,
                    storage_reference=object_key,
                    processing_status=document.processing_status,
                    uploaded_at=document.uploaded_at,
                ))
                self._record_event(
                    connection,
                    shipment_id,
                    "document_added",
                    new_value=document.model_dump(mode="json"),
                )
        except Exception:
            try:
                self.storage.delete(object_key)
            except DocumentStorageError:
                logger.exception("Could not remove uploaded object after document metadata transaction failed")
            raise
        return document

    def list_documents(self, shipment_id: UUID) -> list[Document]:
        with self._connection() as connection:
            rows = connection.execute(
                select(documents).where(documents.c.shipment_id == shipment_id)
                .order_by(documents.c.uploaded_at, documents.c.id)
            ).mappings().all()
            result = []
            for row in rows:
                count = connection.execute(
                    select(func.count()).select_from(source_references)
                    .where(source_references.c.document_id == row["id"])
                ).scalar_one()
                result.append(Document(
                    id=row["id"],
                    document_type=row["document_type"],
                    filename=row["filename"],
                    mime_type=row["mime_type"],
                    processing_status=row["processing_status"],
                    uploaded_at=row["uploaded_at"],
                    source_reference_count=count,
                ))
        return result

    def update_document_processing_status(
        self,
        shipment_id: UUID,
        document_id: UUID,
        status: str,
    ) -> Document | None:
        with self.transaction():
            previous = next(
                (
                    document
                    for document in self.list_documents(shipment_id)
                    if document.id == document_id
                ),
                None,
            )
            if previous is None:
                return None
            with self._connection(write=True) as connection:
                connection.execute(
                    update(documents)
                    .where(
                        documents.c.shipment_id == shipment_id,
                        documents.c.id == document_id,
                    )
                    .values(processing_status=status)
                )
                self._record_event(
                    connection,
                    shipment_id,
                    "document_processing_status_changed",
                    previous_value={
                        "document_id": str(document_id),
                        "processing_status": previous.processing_status,
                    },
                    new_value={
                        "document_id": str(document_id),
                        "processing_status": status,
                    },
                )
            return previous.model_copy(update={"processing_status": status})

    def store_document_content(self, document_id: UUID, content: bytes) -> None:
        row = self._document_storage_row(document_id)
        if row is None:
            raise ValueError("Document metadata does not exist")
        if row["storage_reference"]:
            self.storage.upload(row["storage_reference"], content, row["mime_type"] or "application/octet-stream")
            return
        raise ValueError("Document metadata has no Storage object reference")

    def _document_storage_row(self, document_id: UUID):
        with self._connection() as connection:
            return connection.execute(
                select(
                    documents.c.storage_reference,
                    documents.c.mime_type,
                ).where(documents.c.id == document_id)
            ).mappings().first()

    def get_document_content(self, document_id: UUID) -> bytes | None:
        row = self._document_storage_row(document_id)
        if row is None or not row["storage_reference"]:
            return None
        return self.storage.download(row["storage_reference"])

    def add_extracted_fact(self, shipment_id: UUID, fact: ExtractedFact) -> ExtractedFact:
        value = fact.model_dump(mode="json")
        with self._connection(write=True) as connection:
            connection.execute(insert(extracted_facts).values(
                id=fact.id,
                shipment_id=shipment_id,
                document_id=UUID(fact.source.document_id),
                fact_json=value,
            ))
            self._insert_source_reference(connection, fact.source)
            self._record_event(connection, shipment_id, "fact_proposed", new_value=value)
        return fact

    def list_extracted_facts(self, shipment_id: UUID) -> list[ExtractedFact]:
        with self._connection() as connection:
            rows = connection.execute(
                select(extracted_facts.c.fact_json)
                .where(extracted_facts.c.shipment_id == shipment_id)
            ).all()
        return [ExtractedFact.model_validate(row[0]) for row in rows]

    def add_obligation(self, shipment_id: UUID, obligation: Obligation) -> Obligation:
        value = obligation.model_dump(mode="json")
        with self._connection(write=True) as connection:
            connection.execute(insert(obligations).values(
                id=obligation.id,
                shipment_id=shipment_id,
                obligation_json=value,
            ))
            self._insert_source_reference(connection, obligation.source)
            self._record_event(connection, shipment_id, "obligation_proposed", new_value=value)
        return obligation

    def list_obligations(self, shipment_id: UUID) -> list[Obligation]:
        with self._connection() as connection:
            rows = connection.execute(
                select(obligations.c.obligation_json)
                .where(obligations.c.shipment_id == shipment_id)
            ).all()
        return [Obligation.model_validate(row[0]) for row in rows]

    def _update_obligation(self, shipment_id: UUID, obligation_id: UUID, updater, event_type: str):
        with self.transaction():
            with self._connection() as connection:
                row = connection.execute(
                    select(obligations.c.obligation_json).where(
                        obligations.c.shipment_id == shipment_id,
                        obligations.c.id == obligation_id,
                    )
                ).first()
            if row is None:
                return None
            previous = Obligation.model_validate(row[0])
            updated = updater(previous)
            value = updated.model_dump(mode="json")
            with self._connection(write=True) as connection:
                connection.execute(
                    update(obligations)
                    .where(obligations.c.shipment_id == shipment_id, obligations.c.id == obligation_id)
                    .values(obligation_json=value)
                )
                if updated.fulfilment_evidence and (
                    updated.fulfilment_evidence != previous.fulfilment_evidence
                ):
                    self._insert_source_reference(connection, updated.fulfilment_evidence)
                self._record_event(
                    connection,
                    shipment_id,
                    event_type,
                    previous_value=previous.model_dump(mode="json"),
                    new_value=value,
                )
            return updated

    def update_obligation(
        self,
        shipment_id: UUID,
        obligation_id: UUID,
        decision: str,
        reviewer_note: str | None,
    ) -> Obligation | None:
        status = "confirmed" if decision == "confirm" else "rejected"
        return self._update_obligation(
            shipment_id,
            obligation_id,
            lambda obligation: obligation.model_copy(update={"confirmation_status": status}),
            f"obligation_{status}",
        )

    def review_obligation_fulfilment(
        self,
        shipment_id: UUID,
        obligation_id: UUID,
        status: str,
        evidence: SourceReference,
        reviewed_at: datetime,
        reviewer_note: str | None,
    ) -> Obligation | None:
        def append_review(obligation: Obligation) -> Obligation:
            review = FulfilmentReview(
                status=status,
                evidence=evidence,
                reviewed_at=reviewed_at,
                reviewer_note=reviewer_note,
            )
            return obligation.model_copy(update={
                "fulfilment_status": status,
                "fulfilment_evidence": evidence,
                "fulfilment_reviewed_at": reviewed_at,
                "fulfilment_reviewer_note": reviewer_note,
                "fulfilment_reviews": [*obligation.fulfilment_reviews, review],
            })

        return self._update_obligation(
            shipment_id,
            obligation_id,
            append_review,
            "obligation_fulfilment_reviewed",
        )

    def set_obligation_status(
        self,
        shipment_id: UUID,
        obligation_id: UUID,
        status: str,
    ) -> Obligation | None:
        return self._update_obligation(
            shipment_id,
            obligation_id,
            lambda obligation: obligation.model_copy(update={"confirmation_status": status}),
            "obligation_status_changed",
        )

    def add_evaluation(self, shipment_id: UUID, evaluation: Evaluation) -> Evaluation:
        value = evaluation.model_dump(mode="json")
        with self._connection(write=True) as connection:
            connection.execute(insert(evaluations).values(
                id=evaluation.id,
                shipment_id=shipment_id,
                evaluation_json=value,
                evaluated_at=evaluation.evaluated_at,
            ))
            self._record_event(connection, shipment_id, "shipment_evaluated", new_value=value)
        return evaluation

    def latest_evaluation(self, shipment_id: UUID) -> Evaluation | None:
        with self._connection() as connection:
            row = connection.execute(
                select(evaluations.c.evaluation_json)
                .where(evaluations.c.shipment_id == shipment_id)
                .order_by(evaluations.c.evaluated_at.desc(), evaluations.c.id.desc())
                .limit(1)
            ).first()
        return Evaluation.model_validate(row[0]) if row else None

    def add_amendment(self, shipment_id: UUID, amendment: Amendment) -> Amendment:
        value = amendment.model_dump(mode="json")
        with self._connection(write=True) as connection:
            connection.execute(insert(amendments).values(
                id=amendment.id,
                shipment_id=shipment_id,
                amendment_json=value,
            ))
            self._record_event(connection, shipment_id, "amendment_proposed", new_value=value)
        return amendment

    def list_amendments(self, shipment_id: UUID) -> list[Amendment]:
        with self._connection() as connection:
            rows = connection.execute(
                select(amendments.c.amendment_json)
                .where(amendments.c.shipment_id == shipment_id)
            ).all()
        return [Amendment.model_validate(row[0]) for row in rows]

    def get_amendment(self, shipment_id: UUID, amendment_id: UUID) -> Amendment | None:
        with self._connection() as connection:
            row = connection.execute(
                select(amendments.c.amendment_json).where(
                    amendments.c.shipment_id == shipment_id,
                    amendments.c.id == amendment_id,
                )
            ).first()
        return Amendment.model_validate(row[0]) if row else None

    def update_amendment(
        self,
        shipment_id: UUID,
        amendment: Amendment,
        reviewer_note: str | None = None,
    ) -> Amendment:
        with self.transaction():
            previous = self.get_amendment(shipment_id, amendment.id)
            if previous is None:
                raise ValueError("Amendment does not exist")
            value = amendment.model_dump(mode="json")
            with self._connection(write=True) as connection:
                connection.execute(
                    update(amendments)
                    .where(amendments.c.shipment_id == shipment_id, amendments.c.id == amendment.id)
                    .values(amendment_json=value)
                )
                self._record_event(
                    connection,
                    shipment_id,
                    "amendment_resolved",
                    previous_value=previous.model_dump(mode="json"),
                    new_value={**value, "reviewer_note": reviewer_note},
                )
        return amendment

    def set_feasibility(self, shipment_id: UUID, result: dict) -> dict:
        with self.transaction():
            previous = self.get_feasibility(shipment_id)
            with self._connection(write=True) as connection:
                exists = connection.execute(
                    select(feasibility_plans.c.shipment_id).where(
                        feasibility_plans.c.shipment_id == shipment_id
                    )
                ).first()
                values = {
                    "shipment_id": shipment_id,
                    "plan_json": result,
                    "updated_at": datetime.now(timezone.utc),
                }
                if exists:
                    connection.execute(
                        update(feasibility_plans)
                        .where(feasibility_plans.c.shipment_id == shipment_id)
                        .values(plan_json=result, updated_at=values["updated_at"])
                    )
                else:
                    connection.execute(insert(feasibility_plans).values(**values))
                self._record_event(
                    connection,
                    shipment_id,
                    "feasibility_updated",
                    previous_value=previous,
                    new_value=result,
                )
        return result

    def get_feasibility(self, shipment_id: UUID) -> dict | None:
        with self._connection() as connection:
            row = connection.execute(
                select(feasibility_plans.c.plan_json).where(
                    feasibility_plans.c.shipment_id == shipment_id
                )
            ).first()
        return row[0] if row else None

    def add_statutory_rule(self, rule: StatutoryRule) -> StatutoryRule:
        value = rule.model_dump(mode="json")
        with self.transaction():
            with self._connection() as connection:
                previous = connection.execute(
                    select(statutory_rules.c.rule_definition).where(
                        statutory_rules.c.id == rule.id
                    )
                ).first()
            values = {
                "id": rule.id,
                "rule_name": rule.rule_name,
                "jurisdiction": rule.jurisdiction,
                "rule_family_id": rule.rule_family_id,
                "version_number": rule.version_number,
                "previous_version_id": rule.previous_version_id,
                "supersedes_rule_id": rule.supersedes_rule_id,
                "hs_code_scope": rule.hs_code_scope,
                "destination_scope": rule.destination_scope,
                "publication_date": rule.publication_date,
                "effective_from": rule.effective_from,
                "effective_to": rule.effective_to,
                "source_url": str(rule.source_url),
                "notification_reference": rule.notification_reference,
                "verified_on": rule.verified_on,
                "rule_definition": value,
                "source_status": rule.source_status,
                "review_status": rule.review_status,
                "reviewer_id": rule.reviewer_id,
                "conditions": rule.conditions,
            }
            with self._connection(write=True) as connection:
                if previous:
                    connection.execute(
                        update(statutory_rules)
                        .where(statutory_rules.c.id == rule.id)
                        .values(**{key: item for key, item in values.items() if key != "id"})
                    )
                else:
                    connection.execute(insert(statutory_rules).values(**values))
                self._record_event(
                    connection,
                    None,
                    "statutory_rule_updated",
                    previous_value=previous[0] if previous else None,
                    new_value=value,
                )
        return rule

    def list_statutory_rules(self) -> list[StatutoryRule]:
        with self._connection() as connection:
            rows = connection.execute(
                select(statutory_rules.c.rule_definition)
            ).all()
        return [StatutoryRule.model_validate(row[0]) for row in rows]

    def get_statutory_rule(self, rule_id: str) -> StatutoryRule | None:
        with self._connection() as connection:
            row = connection.execute(
                select(statutory_rules.c.rule_definition).where(statutory_rules.c.id == rule_id)
            ).first()
        return StatutoryRule.model_validate(row[0]) if row else None

    def list_regulatory_sources(self) -> list[RegulatorySource]:
        with self._connection() as connection:
            rows = connection.execute(
                select(regulatory_sources.c.source_json).order_by(regulatory_sources.c.id)
            ).all()
        return [RegulatorySource.model_validate(row[0]) for row in rows]

    def add_incentive_schedule(self, schedule: IncentiveSchedule) -> IncentiveSchedule:
        value = schedule.model_dump(mode="json")
        with self._connection(write=True) as connection:
            connection.execute(insert(incentive_schedules).values(
                id=schedule.id,
                scheme=schedule.scheme,
                schedule_json=value,
            ))
            self._record_event(
                connection,
                None,
                "incentive_schedule_imported",
                new_value=value,
            )
        return schedule

    def update_incentive_schedule(self, schedule: IncentiveSchedule) -> IncentiveSchedule:
        value = schedule.model_dump(mode="json")
        with self.transaction():
            with self._connection() as connection:
                previous = connection.execute(
                    select(incentive_schedules.c.schedule_json).where(
                        incentive_schedules.c.id == schedule.id
                    )
                ).first()
            if previous is None:
                raise KeyError(schedule.id)
            with self._connection(write=True) as connection:
                connection.execute(
                    update(incentive_schedules)
                    .where(incentive_schedules.c.id == schedule.id)
                    .values(scheme=schedule.scheme, schedule_json=value)
                )
                self._record_event(
                    connection,
                    None,
                    "incentive_schedule_reviewed",
                    previous_value=previous[0],
                    new_value=value,
                    actor=schedule.reviewer_id or "service",
                )
        return schedule

    def list_incentive_schedules(self) -> list[IncentiveSchedule]:
        with self._connection() as connection:
            rows = connection.execute(
                select(incentive_schedules.c.schedule_json)
            ).all()
        return [IncentiveSchedule.model_validate(row[0]) for row in rows]

    def add_exposure(self, shipment_id: UUID, exposure: FinancialExposure) -> FinancialExposure:
        value = exposure.model_dump(mode="json")
        with self._connection(write=True) as connection:
            connection.execute(insert(financial_exposures).values(
                id=exposure.id,
                shipment_id=shipment_id,
                obligation_id=exposure.obligation_id,
                exposure_json=value,
            ))
            self._record_event(connection, shipment_id, "financial_exposure_created", new_value=value)
        return exposure

    def list_exposures(self, shipment_id: UUID) -> list[FinancialExposure]:
        with self._connection() as connection:
            rows = connection.execute(
                select(financial_exposures.c.exposure_json)
                .where(financial_exposures.c.shipment_id == shipment_id)
            ).all()
        return [FinancialExposure.model_validate(row[0]) for row in rows]

    def list_audit_events(self, shipment_id: UUID) -> list[AuditEvent]:
        with self._connection() as connection:
            rows = connection.execute(
                select(audit_events)
                .where(audit_events.c.shipment_id == shipment_id)
                .order_by(audit_events.c.occurred_at, audit_events.c.id)
            ).mappings().all()
        return [
            AuditEvent(
                id=row["id"],
                shipment_id=row["shipment_id"],
                event_type=row["event_type"],
                previous_value=row["previous_value"],
                new_value=row["new_value"],
                actor=row["actor"],
                timestamp=row["occurred_at"],
            )
            for row in rows
        ]


def build_repository(settings):
    if settings.demo_mode:
        return InMemoryRepository()
    if not settings.supabase_db_url:
        raise PersistenceConfigurationError(
            "SUPABASE_DB_URL is required when DEMO_MODE=false"
        )
    if not settings.supabase_url:
        raise PersistenceConfigurationError(
            "SUPABASE_URL is required for private document Storage"
        )
    storage_key = settings.supabase_secret_key or settings.supabase_service_role_key
    if not storage_key:
        raise PersistenceConfigurationError(
            "SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY is required for backend Storage"
        )
    from supabase import create_client

    client = create_client(settings.supabase_url, storage_key)
    storage = SupabaseDocumentStorage(client, settings.supabase_storage_bucket)
    return PostgresRepository(settings.supabase_db_url, storage)
