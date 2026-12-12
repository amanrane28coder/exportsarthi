import csv, io, json, os
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4
from .engine import OperationsError, generate_impact_report, simulate_change
from .models import OperationalEvent, OperationalEventCreate, OperationalRecord, OperationalRecordCreate

TYPE_HELPERS = {
    "create_supplier": "supplier", "register_material": "material", "save_bom": "bom",
    "record_procurement": "procurement", "record_production_stage": "production",
    "record_inspection": "inspection", "record_packing": "packing",
    "record_logistics_milestone": "port_milestone",
}

class OperationsStore:
    """Persistent JSON store (OPERATIONS_STORE_PATH) mirroring migration 004 tables.
    Production persistence target is Supabase tables in 004; JSON keeps demo restart-safe."""
    def __init__(self, path: str | None = None):
        self.path = Path(path or os.environ.get("OPERATIONS_STORE_PATH", "")) if (path or os.environ.get("OPERATIONS_STORE_PATH")) else None
        self.records: dict[str, list[dict]] = {}
        self.reports: dict[str, list[dict]] = {}
        self.simulations: dict[str, dict] = {}
        self.events: dict[str, list[dict]] = {}
        if self.path and self.path.exists():
            data = json.loads(self.path.read_text())
            self.records, self.reports = data.get("records", {}), data.get("reports", {})
            self.events = data.get("events", {})
    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"records": self.records, "reports": self.reports, "events": self.events}, indent=2))
    def list_records(self, shipment_id: UUID) -> list[OperationalRecord]:
        return [OperationalRecord.model_validate(r) for r in self.records.get(str(shipment_id), [])]
    def add_record(self, shipment_id: UUID, payload: OperationalRecordCreate) -> OperationalRecord:
        existing = self.list_records(shipment_id)
        if any(r.external_id == payload.external_id for r in existing):
            raise OperationsError(f"external_id already exists: {payload.external_id}")
        now = datetime.now(timezone.utc)
        record = OperationalRecord(**payload.model_dump(), shipment_id=shipment_id, created_at=now, updated_at=now)
        self.records.setdefault(str(shipment_id), []).append(record.model_dump(mode="json")); self._save()
        return record
    def replace_records(self, shipment_id: UUID, records: list[OperationalRecord]):
        now = datetime.now(timezone.utc)
        for r in records: r.updated_at = now
        self.records[str(shipment_id)] = [r.model_dump(mode="json") for r in records]; self._save()
    def _parse_csv(self, csv_text: str, source: str):
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        payloads, errors = [], []
        for i, row in enumerate(rows, start=2):
            try:
                payloads.append(OperationalRecordCreate(
                    external_id=(row.get("external_id") or "").strip(), record_type=(row.get("record_type") or "").strip(),
                    name=(row.get("name") or "").strip(),
                    duration_days=int(row["duration_days"]) if row.get("duration_days") else None,
                    depends_on=[x.strip() for x in (row.get("depends_on") or "").split(";") if x.strip()],
                    planned_start=row.get("planned_start") or None,
                    planned_finish=row.get("planned_finish") or None,
                    due_date=row.get("due_date") or None,
                    provenance=row.get("provenance") or "USER_INPUT",
                    source=row.get("source") or source))
            except Exception as exc:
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
        return {"rows": rows, "errors": errors, "valid": not errors and all(r["action"]=="create" for r in rows),
                "create_count": sum(r["action"]=="create" for r in rows), "source": source}
    def import_csv(self, shipment_id: UUID, csv_text: str, source: str) -> list[OperationalRecord]:
        preview = self.preview_csv(shipment_id, csv_text, source)
        if not preview["valid"]:
            raise OperationsError(f"CSV import rejected: {preview['errors'] or 'duplicate external_id rows'}")
        payloads, _ = self._parse_csv(csv_text, source)
        return [self.add_record(shipment_id, p) for p in payloads]
    # --- live events inbox ---
    def create_event(self, shipment_id: UUID, payload: OperationalEventCreate) -> OperationalEvent:
        record = next((r for r in self.list_records(shipment_id) if r.external_id == payload.record_external_id), None)
        if record is None: raise OperationsError(f"Changed record not found: {payload.record_external_id}")
        if payload.shift_days is None and not payload.new_values:
            raise OperationsError("Event needs shift_days or new_values")
        old = {}
        for k in payload.new_values:
            if k not in OperationalRecordCreate.model_fields: raise OperationsError(f"Unknown field: {k}")
            v = getattr(record, k); old[k] = str(v) if v is not None else None
        if payload.shift_days is not None:
            old["planned_start"] = str(record.planned_start) if record.planned_start else None
        event = OperationalEvent(**payload.model_dump(), shipment_id=shipment_id, record_type=record.record_type,
                                 old_values=old, received_at=datetime.now(timezone.utc))
        self.events.setdefault(str(shipment_id), []).append(event.model_dump(mode="json")); self._save()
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
        items = self.events.get(str(shipment_id), [])
        self.events[str(shipment_id)] = [event.model_dump(mode="json") if e["id"] == str(event.id) else e for e in items]
        self._save()
    def reject_event(self, shipment_id: UUID, event_id: UUID) -> OperationalEvent:
        event = self._get_pending(shipment_id, event_id)
        event.status = "REJECTED"; event.decided_at = datetime.now(timezone.utc)
        self._save_event(shipment_id, event); return event
    def confirm_event(self, shipment_id: UUID, event_id: UUID) -> dict:
        event = self._get_pending(shipment_id, event_id)
        records = self.list_records(shipment_id)
        report = None
        if event.shift_days is not None and event.planning_date and event.deadline:
            sim = simulate_change(records, event.record_external_id, event.shift_days, event.planning_date, event.deadline)
            self.replace_records(shipment_id, sim["changed_records"])
            report = {"id": str(uuid4()), "shipment_id": str(shipment_id),
                      "confirmed_at": datetime.now(timezone.utc).isoformat(), "event_id": str(event.id),
                      **generate_impact_report(sim)}
            self.reports.setdefault(str(shipment_id), []).append(report)
        else:
            updated = []
            for r in records:
                if r.external_id == event.record_external_id:
                    data = r.model_dump(); data.update(event.new_values)
                    if event.shift_days is not None:
                        from datetime import timedelta
                        for f in ("planned_start", "planned_finish"):
                            if data.get(f): data[f] = data[f] + timedelta(days=event.shift_days)
                    r = OperationalRecord.model_validate(data)
                updated.append(r)
            from .engine import validate_graph
            validate_graph(updated); self.replace_records(shipment_id, updated)
        event.status = "CONFIRMED"; event.decided_at = datetime.now(timezone.utc)
        event.impact_report_id = report["id"] if report else None
        self._save_event(shipment_id, event)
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
        self.replace_records(shipment_id, sim["changed_records"])
        report = {"id": str(uuid4()), "shipment_id": str(shipment_id),
                  "confirmed_at": datetime.now(timezone.utc).isoformat(),
                  **generate_impact_report(sim)}
        self.reports.setdefault(str(shipment_id), []).append(report); self._save()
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
