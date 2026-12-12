import csv, io, json, os
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4
from .engine import OperationsError, generate_impact_report, simulate_change
from .models import OperationalRecord, OperationalRecordCreate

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
        if self.path and self.path.exists():
            data = json.loads(self.path.read_text())
            self.records, self.reports = data.get("records", {}), data.get("reports", {})
    def _save(self):
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"records": self.records, "reports": self.reports}, indent=2))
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
    def import_csv(self, shipment_id: UUID, csv_text: str, source: str) -> list[OperationalRecord]:
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        created = []
        for row in rows:
            payload = OperationalRecordCreate(
                external_id=row["external_id"], record_type=row["record_type"], name=row["name"],
                duration_days=int(row["duration_days"]) if row.get("duration_days") else None,
                depends_on=[x.strip() for x in row.get("depends_on", "").split(";") if x.strip()],
                planned_start=row.get("planned_start") or None,
                planned_finish=row.get("planned_finish") or None,
                due_date=row.get("due_date") or None,
                provenance=row.get("provenance") or "USER_INPUT",
                source=row.get("source") or source)
            created.append(self.add_record(shipment_id, payload))
        return created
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
