import csv, io, json, os, re
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4
from pydantic import ValidationError
from .engine import OperationsError, generate_impact_report, simulate_change, validate_graph
from .models import (
    OperationalEvent,
    OperationalEventCreate,
    OperationalRecord,
    OperationalRecordCreate,
    validate_event_proposal,
)

TYPE_HELPERS = {
    "create_supplier": "supplier", "register_material": "material", "save_bom": "bom",
    "record_procurement": "procurement", "record_production_stage": "production",
    "record_inspection": "inspection", "record_packing": "packing",
    "record_logistics_milestone": "port_milestone",
}

class OperationsStore:
    """Offline/demo operations store with optional restart-safe JSON persistence."""
    def __init__(self, path: str | None = None):
        self.path = Path(path or os.environ.get("OPERATIONS_STORE_PATH", "")) if (path or os.environ.get("OPERATIONS_STORE_PATH")) else None
        self.records: dict[str, list[dict]] = {}
        self.reports: dict[str, list[dict]] = {}
        self.simulations: dict[str, dict] = {}
        self.events: dict[str, list[dict]] = {}
        self.plans: dict[str, dict] = {}
        if self.path and self.path.exists():
            data = json.loads(self.path.read_text())
            self.records, self.reports = data.get("records", {}), data.get("reports", {})
            self.events = data.get("events", {})
            self.plans = data.get("plans", {})
    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = self.path.with_name(f"{self.path.name}.{uuid4().hex}.tmp")
            try:
                temporary_path.write_text(json.dumps(
                    {
                        "records": self.records,
                        "reports": self.reports,
                        "events": self.events,
                        "plans": self.plans,
                    },
                    indent=2,
                ))
                os.replace(temporary_path, self.path)
            finally:
                if temporary_path.exists():
                    temporary_path.unlink()
    def _save_shipment_value(self, collection: dict, key: str, value):
        previous = collection.get(key)
        collection[key] = value
        try:
            self._save()
        except OSError:
            if previous is None:
                collection.pop(key, None)
            else:
                collection[key] = previous
            raise
    def list_records(self, shipment_id: UUID) -> list[OperationalRecord]:
        return [OperationalRecord.model_validate(r) for r in self.records.get(str(shipment_id), [])]
    def add_record(self, shipment_id: UUID, payload: OperationalRecordCreate) -> OperationalRecord:
        existing = self.list_records(shipment_id)
        if any(r.external_id == payload.external_id for r in existing):
            raise OperationsError(f"external_id already exists: {payload.external_id}")
        now = datetime.now(timezone.utc)
        record = OperationalRecord(**payload.model_dump(), shipment_id=shipment_id, created_at=now, updated_at=now)
        validate_graph([*existing, record])
        key = str(shipment_id)
        records = [*self.records.get(key, []), record.model_dump(mode="json")]
        self._save_shipment_value(self.records, key, records)
        return record
    def replace_records(self, shipment_id: UUID, records: list[OperationalRecord]):
        now = datetime.now(timezone.utc)
        for r in records: r.updated_at = now
        self._save_shipment_value(
            self.records,
            str(shipment_id),
            [r.model_dump(mode="json") for r in records],
        )
    def save_plan(self, shipment_id: UUID, planning_date, deadline, holidays):
        key = str(shipment_id)
        self._save_shipment_value(self.plans, key, {
            "planning_date": planning_date.isoformat(),
            "deadline": deadline.isoformat(),
            "holidays": [holiday.isoformat() for holiday in holidays],
        })
    def get_plan(self, shipment_id: UUID) -> dict | None:
        return self.plans.get(str(shipment_id))
    @staticmethod
    def _parse_csv(csv_text: str, source: str):
        lines = csv_text.lstrip("\ufeff").splitlines()
        while lines and not lines[0].strip():
            lines.pop(0)
        if not lines:
            return [], [{"row": 1, "error": "CSV header row is required"}]

        delimiter = None
        separator_directive = re.fullmatch(r"\s*sep=(.)\s*", lines[0], re.IGNORECASE)
        if separator_directive:
            delimiter = separator_directive.group(1)
            lines.pop(0)
            while lines and not lines[0].strip():
                lines.pop(0)
        if not lines:
            return [], [{"row": 1, "error": "CSV header row is required"}]

        if delimiter is None:
            sample = "\n".join(lines[:20])
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel
            reader = csv.DictReader(
                io.StringIO("\n".join(lines)),
                dialect=dialect,
                skipinitialspace=True,
                strict=True,
            )
        else:
            reader = csv.DictReader(
                io.StringIO("\n".join(lines)),
                delimiter=delimiter,
                skipinitialspace=True,
                strict=True,
            )
        if not reader.fieldnames:
            return [], [{"row": 1, "error": "CSV header row is required"}]
        aliases = {
            "id": "external_id",
            "record_id": "external_id",
            "task_id": "external_id",
            "externalid": "external_id",
            "type": "record_type",
            "task_type": "record_type",
            "activity_type": "record_type",
            "name": "name",
            "task": "name",
            "task_name": "name",
            "record_name": "name",
            "title": "name",
            "duration": "duration_days",
            "duration_day": "duration_days",
            "duration_in_days": "duration_days",
            "dependencies": "depends_on",
            "prerequisites": "depends_on",
            "start_date": "planned_start",
            "planned_start_date": "planned_start",
            "finish_date": "planned_finish",
            "end_date": "planned_finish",
            "planned_finish_date": "planned_finish",
            "deadline": "due_date",
            "delivery_date": "due_date",
        }

        def normalize_header(header: str) -> str:
            split_camel_case = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", header.strip())
            normalized = re.sub(r"[^a-zA-Z0-9]+", "_", split_camel_case).strip("_").casefold()
            return aliases.get(normalized, normalized)

        normalized_headers = [normalize_header(header) for header in reader.fieldnames]
        if any(not header for header in normalized_headers):
            return [], [{"row": 1, "error": "CSV headers cannot be empty"}]
        if len(normalized_headers) != len(set(normalized_headers)):
            return [], [{"row": 1, "error": "CSV headers must be unique after normalization"}]
        required_headers = {"external_id", "record_type", "name"}
        missing_headers = sorted(required_headers - set(normalized_headers))
        if missing_headers:
            return [], [{
                "row": 1,
                "error": (
                    "Header row was not recognized. Missing required CSV column(s): "
                    f"{', '.join(missing_headers)}. Expected ID, Type, and Name columns."
                ),
            }]
        reader.fieldnames = normalized_headers
        try:
            rows = list(reader)
        except csv.Error as exc:
            return [], [{"row": reader.line_num, "error": f"Malformed CSV: {exc}"}]
        payloads, errors = [], []
        for i, row in enumerate(rows, start=2):
            if not any(value and value.strip() for key, value in row.items() if key is not None):
                continue
            if None in row:
                errors.append({"row": i, "error": "Row has more values than the CSV header"})
                continue
            try:
                duration_text = (row.get("duration_days") or "").strip()
                payloads.append(OperationalRecordCreate(
                    external_id=(row.get("external_id") or "").strip(), record_type=(row.get("record_type") or "").strip(),
                    name=(row.get("name") or "").strip(),
                    duration_days=int(duration_text) if duration_text else None,
                    depends_on=[x.strip() for x in (row.get("depends_on") or "").split(";") if x.strip()],
                    planned_start=(row.get("planned_start") or "").strip() or None,
                    planned_finish=(row.get("planned_finish") or "").strip() or None,
                    due_date=(row.get("due_date") or "").strip() or None,
                    provenance=(row.get("provenance") or "USER_INPUT").strip().upper(),
                    source=(row.get("source") or source).strip()))
            except (ValidationError, ValueError) as exc:
                errors.append({"row": i, "error": str(exc)[:300]})
        return payloads, errors
    def preview_csv(self, shipment_id: UUID, csv_text: str, source: str) -> dict:
        payloads, errors = self._parse_csv(csv_text, source)
        existing = {r.external_id for r in self.list_records(shipment_id)}
        seen, rows = set(), []
        for p in payloads:
            action = "duplicate_existing" if p.external_id in existing else "duplicate_in_file" if p.external_id in seen else "create"
            seen.add(p.external_id)
            rows.append({"external_id": p.external_id, "record_type": p.record_type, "name": p.name,
                         "duration_days": p.duration_days, "depends_on": p.depends_on,
                         "planned_start": str(p.planned_start) if p.planned_start else None,
                         "provenance": p.provenance, "source": p.source, "action": action})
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
        return {"rows": rows, "errors": errors, "valid": bool(rows) and not errors and all(r["action"]=="create" for r in rows),
                "create_count": sum(r["action"]=="create" for r in rows), "source": source}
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
        key = str(shipment_id)
        previous = self.records.get(key)
        staged = [*self.list_records(shipment_id), *records]
        validate_graph(staged)
        self.records[key] = [record.model_dump(mode="json") for record in staged]
        try:
            self._save()
        except OSError:
            if previous is None:
                self.records.pop(key, None)
            else:
                self.records[key] = previous
            raise
        return records
    # --- live events inbox ---
    def create_event(self, shipment_id: UUID, payload: OperationalEventCreate) -> OperationalEvent:
        record = next((r for r in self.list_records(shipment_id) if r.external_id == payload.record_external_id), None)
        if record is None: raise OperationsError(f"Changed record not found: {payload.record_external_id}")
        if payload.shift_days is None and not payload.new_values:
            raise OperationsError("Event needs shift_days or new_values")
        try:
            validate_event_proposal(record, payload)
        except ValidationError as exc:
            raise OperationsError(f"Invalid event values: {exc}") from exc
        old = {}
        for k in payload.new_values:
            v = getattr(record, k); old[k] = str(v) if v is not None else None
        if payload.shift_days is not None:
            old["planned_start"] = str(record.planned_start) if record.planned_start else None
        event = OperationalEvent(**payload.model_dump(), shipment_id=shipment_id, record_type=record.record_type,
                                 old_values=old, received_at=datetime.now(timezone.utc))
        key = str(shipment_id)
        events = [*self.events.get(key, []), event.model_dump(mode="json")]
        self._save_shipment_value(self.events, key, events)
        return event
    def list_events(self, shipment_id: UUID, status: str | None = None) -> list[OperationalEvent]:
        items = [OperationalEvent.model_validate(e) for e in self.events.get(str(shipment_id), [])]
        return [e for e in items if status is None or e.status == status]
    def _get_pending(self, shipment_id: UUID, event_id: UUID) -> OperationalEvent:
        event = next((e for e in self.list_events(shipment_id) if e.id == event_id), None)
        if event is None: raise OperationsError("Event not found")
        if event.status != "PENDING": raise OperationsError(f"Event already {event.status}")
        return event
    def _save_event(self, shipment_id: UUID, event: OperationalEvent):
        key = str(shipment_id)
        items = self.events.get(key, [])
        self._save_shipment_value(
            self.events,
            key,
            [event.model_dump(mode="json") if item["id"] == str(event.id) else item for item in items],
        )
    def reject_event(self, shipment_id: UUID, event_id: UUID) -> OperationalEvent:
        event = self._get_pending(shipment_id, event_id)
        event.status = "REJECTED"; event.decided_at = datetime.now(timezone.utc)
        self._save_event(shipment_id, event); return event
    def confirm_event(self, shipment_id: UUID, event_id: UUID) -> dict:
        event = self._get_pending(shipment_id, event_id)
        records = self.list_records(shipment_id)
        key = str(shipment_id)
        previous_records = deepcopy(self.records.get(key))
        previous_reports = deepcopy(self.reports.get(key))
        previous_events = deepcopy(self.events.get(key))
        report = None
        if event.shift_days is not None and event.planning_date and event.deadline and not event.new_values:
            sim = simulate_change(records, event.record_external_id, event.shift_days, event.planning_date, event.deadline)
            self.records[key] = [record.model_dump(mode="json") for record in sim["changed_records"]]
            report = {"id": str(uuid4()), "shipment_id": str(shipment_id),
                      "confirmed_at": datetime.now(timezone.utc).isoformat(), "event_id": str(event.id),
                      **generate_impact_report(sim)}
            self.reports.setdefault(key, []).append(report)
        else:
            updated = []
            for r in records:
                if r.external_id == event.record_external_id:
                    data = r.model_dump(); data.update(event.new_values)
                    if event.shift_days is not None:
                        from datetime import timedelta
                        for f in ("planned_start", "planned_finish"):
                            if f not in event.new_values and data.get(f):
                                data[f] = data[f] + timedelta(days=event.shift_days)
                    r = OperationalRecord.model_validate(data)
                updated.append(r)
            validate_graph(updated)
            now = datetime.now(timezone.utc)
            for record in updated:
                record.updated_at = now
            self.records[key] = [record.model_dump(mode="json") for record in updated]
        event.status = "CONFIRMED"; event.decided_at = datetime.now(timezone.utc)
        event.impact_report_id = report["id"] if report else None
        self.events[key] = [
            event.model_dump(mode="json") if item["id"] == str(event.id) else item
            for item in self.events.get(key, [])
        ]
        try:
            self._save()
        except OSError:
            if previous_records is None:
                self.records.pop(key, None)
            else:
                self.records[key] = previous_records
            if previous_reports is None:
                self.reports.pop(key, None)
            else:
                self.reports[key] = previous_reports
            if previous_events is None:
                self.events.pop(key, None)
            else:
                self.events[key] = previous_events
            raise
        return {"event": event.model_dump(mode="json"), "impact_report": report}
    def simulate(self, shipment_id: UUID, req) -> dict:
        sim = simulate_change(self.list_records(shipment_id), req.record_external_id,
                              req.shift_days, req.planning_date, req.deadline, req.holidays)
        sid = str(uuid4())
        self.simulations[sid] = {"shipment_id": str(shipment_id), "simulation": sim}
        return {"simulation_id": sid, **generate_impact_report(sim)}
    def confirm_change_and_refresh(self, shipment_id: UUID, simulation_id: str) -> dict:
        entry = self.simulations.pop(simulation_id, None)
        if not entry or entry["shipment_id"] != str(shipment_id):
            raise OperationsError("Simulation not found")
        sim = entry["simulation"]
        key = str(shipment_id)
        previous_records = deepcopy(self.records.get(key))
        previous_reports = deepcopy(self.reports.get(key))
        now = datetime.now(timezone.utc)
        for record in sim["changed_records"]:
            record.updated_at = now
        self.records[key] = [record.model_dump(mode="json") for record in sim["changed_records"]]
        report = {"id": str(uuid4()), "shipment_id": str(shipment_id),
                  "confirmed_at": datetime.now(timezone.utc).isoformat(),
                  **generate_impact_report(sim)}
        self.reports.setdefault(key, []).append(report)
        try:
            self._save()
        except OSError:
            if previous_records is None:
                self.records.pop(key, None)
            else:
                self.records[key] = previous_records
            if previous_reports is None:
                self.reports.pop(key, None)
            else:
                self.reports[key] = previous_reports
            self.simulations[simulation_id] = entry
            raise
        return report
    def cancel_simulation(self, shipment_id: UUID, simulation_id: str) -> dict:
        entry = self.simulations.pop(simulation_id, None)
        if not entry or entry["shipment_id"] != str(shipment_id):
            raise OperationsError("Simulation not found")
        return {"simulation_id": simulation_id, "status": "cancelled"}
    def list_reports(self, shipment_id: UUID) -> list[dict]:
        return list(self.reports.get(str(shipment_id), []))

def make_type_helper(store: OperationsStore, record_type: str):
    def helper(shipment_id: UUID, payload: OperationalRecordCreate) -> OperationalRecord:
        return store.add_record(shipment_id, payload.model_copy(update={"record_type": record_type}))
    return helper
