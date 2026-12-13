from datetime import datetime, timezone
from uuid import UUID, uuid4

from sqlalchemy import (
    ARRAY,
    JSON,
    Column,
    Date,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    Uuid,
    delete,
    insert,
    select,
    update,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError
from pydantic import ValidationError
from app.modules.operations.engine import (
    OperationsError,
    generate_impact_report,
    simulate_change,
    validate_graph,
)
from app.modules.operations.models import (
    OperationalEvent,
    OperationalEventCreate,
    OperationalRecord,
    OperationalRecordCreate,
    validate_event_proposal,
)
from app.modules.operations.store import OperationsStore


metadata = MetaData()
json_type = JSONB().with_variant(JSON(), "sqlite")
string_array_type = ARRAY(String).with_variant(JSON(), "sqlite")
date_array_type = ARRAY(Date).with_variant(JSON(), "sqlite")

operational_records = Table(
    "operational_records",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), nullable=False),
    Column("external_id", String, nullable=False),
    Column("record_type", String, nullable=False),
    Column("name", String, nullable=False),
    Column("duration_days", Integer),
    Column("depends_on", string_array_type, nullable=False),
    Column("planned_start", Date),
    Column("planned_finish", Date),
    Column("due_date", Date),
    Column("actual_start", Date),
    Column("actual_finish", Date),
    Column("status", String, nullable=False),
    Column("provenance", String, nullable=False),
    Column("source", Text, nullable=False),
    Column("metadata", json_type, nullable=False),
    Column("created_at", DateTime(timezone=True), nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)
operational_dependencies = Table(
    "operational_dependencies",
    metadata,
    Column("shipment_id", Uuid(as_uuid=True), primary_key=True),
    Column("source_external_id", String, primary_key=True),
    Column("target_external_id", String, primary_key=True),
    Column("relationship", String, primary_key=True),
)
operational_impact_reports = Table(
    "operational_impact_reports",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), nullable=False),
    Column("report_json", json_type, nullable=False),
    Column("confirmed_at", DateTime(timezone=True), nullable=False),
)
operational_events = Table(
    "operational_events",
    metadata,
    Column("id", Uuid(as_uuid=True), primary_key=True),
    Column("shipment_id", Uuid(as_uuid=True), nullable=False),
    Column("record_external_id", String, nullable=False),
    Column("record_type", String, nullable=False),
    Column("event_type", String, nullable=False),
    Column("shift_days", Integer),
    Column("old_values", json_type, nullable=False),
    Column("new_values", json_type, nullable=False),
    Column("source", Text, nullable=False),
    Column("provenance", String, nullable=False),
    Column("evidence", Text, nullable=False),
    Column("source_timestamp", DateTime(timezone=True)),
    Column("planning_date", Date),
    Column("deadline", Date),
    Column("status", String, nullable=False),
    Column("received_at", DateTime(timezone=True), nullable=False),
    Column("decided_at", DateTime(timezone=True)),
    Column("impact_report_id", Uuid(as_uuid=True)),
)
operational_schedule_inputs = Table(
    "operational_schedule_inputs",
    metadata,
    Column("shipment_id", Uuid(as_uuid=True), primary_key=True),
    Column("planning_date", Date, nullable=False),
    Column("deadline", Date, nullable=False),
    Column("holidays", date_array_type, nullable=False),
    Column("updated_at", DateTime(timezone=True), nullable=False),
)


class PostgresOperationsStore:
    """Operations adapter using the migration 004-007 PostgreSQL tables."""

    def __init__(self, repository):
        self.repository = repository
        self.simulations: dict[str, dict] = {}

    def _connection(self, write: bool = False):
        return self.repository._connection(write=write)

    @staticmethod
    def _record_values(record: OperationalRecord) -> dict:
        return {
            "id": record.id,
            "shipment_id": record.shipment_id,
            "external_id": record.external_id,
            "record_type": record.record_type,
            "name": record.name,
            "duration_days": record.duration_days,
            "depends_on": record.depends_on,
            "planned_start": record.planned_start,
            "planned_finish": record.planned_finish,
            "due_date": record.due_date,
            "actual_start": record.actual_start,
            "actual_finish": record.actual_finish,
            "status": record.status,
            "provenance": record.provenance,
            "source": record.source,
            "metadata": record.metadata,
            "created_at": record.created_at,
            "updated_at": record.updated_at,
        }

    @staticmethod
    def _insert_record(connection: Connection, record: OperationalRecord) -> None:
        connection.execute(insert(operational_records).values(**PostgresOperationsStore._record_values(record)))
        for dependency in record.depends_on:
            connection.execute(insert(operational_dependencies).values(
                shipment_id=record.shipment_id,
                source_external_id=dependency,
                target_external_id=record.external_id,
                relationship="prerequisite",
            ))

    @staticmethod
    def _event_values(event: OperationalEvent) -> dict:
        return {
            "id": event.id,
            "shipment_id": event.shipment_id,
            "record_external_id": event.record_external_id,
            "record_type": event.record_type,
            "event_type": event.event_type,
            "shift_days": event.shift_days,
            "old_values": event.old_values,
            "new_values": event.new_values,
            "source": event.source,
            "provenance": event.provenance,
            "evidence": event.evidence,
            "source_timestamp": event.source_timestamp,
            "planning_date": event.planning_date,
            "deadline": event.deadline,
            "status": event.status,
            "received_at": event.received_at,
            "decided_at": event.decided_at,
            "impact_report_id": UUID(event.impact_report_id) if event.impact_report_id else None,
        }

    def list_records(self, shipment_id: UUID) -> list[OperationalRecord]:
        with self._connection() as connection:
            rows = connection.execute(
                select(operational_records)
                .where(operational_records.c.shipment_id == shipment_id)
                .order_by(operational_records.c.created_at, operational_records.c.external_id)
            ).mappings()
            return [OperationalRecord.model_validate(dict(row)) for row in rows]

    def add_record(self, shipment_id: UUID, payload: OperationalRecordCreate) -> OperationalRecord:
        if any(record.external_id == payload.external_id for record in self.list_records(shipment_id)):
            raise OperationsError(f"external_id already exists: {payload.external_id}")
        now = datetime.now(timezone.utc)
        record = OperationalRecord(
            **payload.model_dump(),
            shipment_id=shipment_id,
            created_at=now,
            updated_at=now,
        )
        validate_graph([*self.list_records(shipment_id), record])
        try:
            with self.repository.transaction():
                with self._connection(write=True) as connection:
                    self._insert_record(connection, record)
        except IntegrityError as exc:
            raise OperationsError(f"external_id already exists: {payload.external_id}") from exc
        return record

    def replace_records(self, shipment_id: UUID, records: list[OperationalRecord]) -> None:
        validate_graph(records)
        now = datetime.now(timezone.utc)
        for record in records:
            record.updated_at = now
        with self.repository.transaction():
            with self._connection(write=True) as connection:
                connection.execute(delete(operational_dependencies).where(
                    operational_dependencies.c.shipment_id == shipment_id,
                ))
                connection.execute(delete(operational_records).where(
                    operational_records.c.shipment_id == shipment_id,
                ))
                for record in records:
                    self._insert_record(connection, record)

    def _parse_csv(self, csv_text: str, source: str):
        return OperationsStore._parse_csv(csv_text, source)

    def preview_csv(self, shipment_id: UUID, csv_text: str, source: str) -> dict:
        payloads, errors = self._parse_csv(csv_text, source)
        existing = {record.external_id for record in self.list_records(shipment_id)}
        seen: set[str] = set()
        rows = []
        for payload in payloads:
            action = (
                "duplicate_existing" if payload.external_id in existing
                else "duplicate_in_file" if payload.external_id in seen
                else "create"
            )
            seen.add(payload.external_id)
            rows.append({
                "external_id": payload.external_id,
                "record_type": payload.record_type,
                "name": payload.name,
                "duration_days": payload.duration_days,
                "depends_on": payload.depends_on,
                "planned_start": str(payload.planned_start) if payload.planned_start else None,
                "provenance": payload.provenance,
                "source": payload.source,
                "action": action,
            })
        if not errors and not rows:
            errors.append({"row": 1, "error": "CSV must contain at least one data row"})
        if not errors and rows and all(row["action"] == "create" for row in rows):
            now = datetime.now(timezone.utc)
            staged = [
                OperationalRecord(
                    **payload.model_dump(),
                    shipment_id=shipment_id,
                    created_at=now,
                    updated_at=now,
                )
                for payload in payloads
            ]
            try:
                validate_graph([*self.list_records(shipment_id), *staged])
            except OperationsError as exc:
                errors.append({"row": 0, "error": f"Dependency graph: {exc}"})
        valid = bool(rows) and not errors and all(row["action"] == "create" for row in rows)
        return {
            "rows": rows,
            "errors": errors,
            "valid": valid,
            "create_count": sum(row["action"] == "create" for row in rows),
            "source": source,
        }

    def import_csv(self, shipment_id: UUID, csv_text: str, source: str) -> list[OperationalRecord]:
        preview = self.preview_csv(shipment_id, csv_text, source)
        if not preview["valid"]:
            raise OperationsError(f"CSV import rejected: {preview['errors'] or 'duplicate external_id rows'}")
        payloads, _ = self._parse_csv(csv_text, source)
        now = datetime.now(timezone.utc)
        records = [
            OperationalRecord(
                **payload.model_dump(),
                shipment_id=shipment_id,
                created_at=now,
                updated_at=now,
            )
            for payload in payloads
        ]
        validate_graph([*self.list_records(shipment_id), *records])
        with self.repository.transaction():
            with self._connection(write=True) as connection:
                for record in records:
                    self._insert_record(connection, record)
        return records

    def create_event(self, shipment_id: UUID, payload: OperationalEventCreate) -> OperationalEvent:
        record = next(
            (item for item in self.list_records(shipment_id) if item.external_id == payload.record_external_id),
            None,
        )
        if record is None:
            raise OperationsError(f"Changed record not found: {payload.record_external_id}")
        if payload.shift_days is None and not payload.new_values:
            raise OperationsError("Event needs shift_days or new_values")
        try:
            validate_event_proposal(record, payload)
        except ValidationError as exc:
            raise OperationsError(f"Invalid event values: {exc}") from exc
        old_values = {}
        for key in payload.new_values:
            value = getattr(record, key)
            old_values[key] = value.isoformat() if hasattr(value, "isoformat") else value
        if payload.shift_days is not None:
            old_values["planned_start"] = record.planned_start.isoformat() if record.planned_start else None
        event = OperationalEvent(
            **payload.model_dump(),
            shipment_id=shipment_id,
            record_type=record.record_type,
            old_values=old_values,
            received_at=datetime.now(timezone.utc),
        )
        with self.repository.transaction():
            with self._connection(write=True) as connection:
                connection.execute(insert(operational_events).values(**self._event_values(event)))
        return event

    @staticmethod
    def _event_from_row(row) -> OperationalEvent:
        return OperationalEvent.model_validate(dict(row))

    def list_events(self, shipment_id: UUID, status: str | None = None) -> list[OperationalEvent]:
        statement = select(operational_events).where(operational_events.c.shipment_id == shipment_id)
        if status is not None:
            statement = statement.where(operational_events.c.status == status)
        statement = statement.order_by(operational_events.c.received_at.desc())
        with self._connection() as connection:
            return [self._event_from_row(row) for row in connection.execute(statement).mappings()]

    def _get_pending(self, shipment_id: UUID, event_id: UUID) -> OperationalEvent:
        event = next((item for item in self.list_events(shipment_id) if item.id == event_id), None)
        if event is None:
            raise OperationsError("Event not found")
        if event.status != "PENDING":
            raise OperationsError(f"Event already {event.status}")
        return event

    def _save_event(self, connection: Connection, event: OperationalEvent) -> None:
        result = connection.execute(
            update(operational_events)
            .where(
                operational_events.c.id == event.id,
                operational_events.c.shipment_id == event.shipment_id,
                operational_events.c.status == "PENDING",
            )
            .values(
                status=event.status,
                decided_at=event.decided_at,
                impact_report_id=UUID(event.impact_report_id) if event.impact_report_id else None,
            )
        )
        if result.rowcount != 1:
            raise OperationsError("Event is no longer pending")

    def reject_event(self, shipment_id: UUID, event_id: UUID) -> OperationalEvent:
        event = self._get_pending(shipment_id, event_id)
        event.status = "REJECTED"
        event.decided_at = datetime.now(timezone.utc)
        with self.repository.transaction():
            with self._connection(write=True) as connection:
                self._save_event(connection, event)
        return event

    def _insert_report(self, connection: Connection, report: dict) -> None:
        connection.execute(insert(operational_impact_reports).values(
            id=UUID(report["id"]),
            shipment_id=UUID(report["shipment_id"]),
            report_json=report,
            confirmed_at=datetime.fromisoformat(report["confirmed_at"]),
        ))

    def confirm_event(self, shipment_id: UUID, event_id: UUID) -> dict:
        event = self._get_pending(shipment_id, event_id)
        records = self.list_records(shipment_id)
        report = None
        with self.repository.transaction():
            with self._connection(write=True) as connection:
                if event.shift_days is not None and event.planning_date and event.deadline and not event.new_values:
                    simulation = simulate_change(
                        records,
                        event.record_external_id,
                        event.shift_days,
                        event.planning_date,
                        event.deadline,
                    )
                    self.replace_records(shipment_id, simulation["changed_records"])
                    report = {
                        "id": str(uuid4()),
                        "shipment_id": str(shipment_id),
                        "confirmed_at": datetime.now(timezone.utc).isoformat(),
                        "event_id": str(event.id),
                        **generate_impact_report(simulation),
                    }
                    self._insert_report(connection, report)
                else:
                    updated = []
                    for record in records:
                        if record.external_id == event.record_external_id:
                            data = record.model_dump()
                            data.update(event.new_values)
                            if event.shift_days is not None:
                                from datetime import timedelta
                                for field in ("planned_start", "planned_finish"):
                                    if field not in event.new_values and data.get(field):
                                        data[field] += timedelta(days=event.shift_days)
                            record = OperationalRecord.model_validate(data)
                        updated.append(record)
                    validate_graph(updated)
                    self.replace_records(shipment_id, updated)
                event.status = "CONFIRMED"
                event.decided_at = datetime.now(timezone.utc)
                event.impact_report_id = report["id"] if report else None
                self._save_event(connection, event)
        return {"event": event.model_dump(mode="json"), "impact_report": report}

    def simulate(self, shipment_id: UUID, req) -> dict:
        simulation = simulate_change(
            self.list_records(shipment_id),
            req.record_external_id,
            req.shift_days,
            req.planning_date,
            req.deadline,
            req.holidays,
        )
        simulation_id = str(uuid4())
        self.simulations[simulation_id] = {
            "shipment_id": str(shipment_id),
            "simulation": simulation,
        }
        return {"simulation_id": simulation_id, **generate_impact_report(simulation)}

    def confirm_change_and_refresh(self, shipment_id: UUID, simulation_id: str) -> dict:
        entry = self.simulations.get(simulation_id)
        if not entry or entry["shipment_id"] != str(shipment_id):
            raise OperationsError("Simulation not found")
        simulation = entry["simulation"]
        report = {
            "id": str(uuid4()),
            "shipment_id": str(shipment_id),
            "confirmed_at": datetime.now(timezone.utc).isoformat(),
            **generate_impact_report(simulation),
        }
        with self.repository.transaction():
            self.replace_records(shipment_id, simulation["changed_records"])
            with self._connection(write=True) as connection:
                self._insert_report(connection, report)
        self.simulations.pop(simulation_id, None)
        return report

    def cancel_simulation(self, shipment_id: UUID, simulation_id: str) -> dict:
        entry = self.simulations.get(simulation_id)
        if not entry or entry["shipment_id"] != str(shipment_id):
            raise OperationsError("Simulation not found")
        self.simulations.pop(simulation_id, None)
        return {"simulation_id": simulation_id, "status": "cancelled"}

    def save_plan(self, shipment_id: UUID, planning_date, deadline, holidays) -> None:
        with self.repository.transaction():
            with self._connection(write=True) as connection:
                values = {
                    "planning_date": planning_date,
                    "deadline": deadline,
                    "holidays": (
                        holidays if connection.dialect.name == "postgresql"
                        else [value.isoformat() for value in holidays]
                    ),
                    "updated_at": datetime.now(timezone.utc),
                }
                exists = connection.execute(
                    select(operational_schedule_inputs.c.shipment_id)
                    .where(operational_schedule_inputs.c.shipment_id == shipment_id)
                ).first()
                if exists:
                    connection.execute(
                        update(operational_schedule_inputs)
                        .where(operational_schedule_inputs.c.shipment_id == shipment_id)
                        .values(**values)
                    )
                else:
                    connection.execute(
                        insert(operational_schedule_inputs)
                        .values(shipment_id=shipment_id, **values)
                    )

    def get_plan(self, shipment_id: UUID) -> dict | None:
        with self._connection() as connection:
            row = connection.execute(
                select(operational_schedule_inputs)
                .where(operational_schedule_inputs.c.shipment_id == shipment_id)
            ).mappings().first()
        if row is None:
            return None
        return {
            "planning_date": row["planning_date"].isoformat(),
            "deadline": row["deadline"].isoformat(),
            "holidays": [
                value.isoformat() if hasattr(value, "isoformat") else str(value)
                for value in row["holidays"]
            ],
        }

    def list_reports(self, shipment_id: UUID) -> list[dict]:
        with self._connection() as connection:
            rows = connection.execute(
                select(operational_impact_reports.c.report_json)
                .where(operational_impact_reports.c.shipment_id == shipment_id)
                .order_by(operational_impact_reports.c.confirmed_at)
            )
            return [row[0] for row in rows]
