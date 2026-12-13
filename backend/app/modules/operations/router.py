from uuid import UUID
from datetime import date, datetime, timezone
from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from .email_ingest import extract_event
from .engine import OperationsError, build_operational_graph, calculate_feasibility
from .models import CsvImportRequest, OperationalEventCreate, OperationalRecordCreate, ScheduleRequest, SimulateRequest
from .postgres_store import PostgresOperationsStore
from .store import OperationsStore

store = OperationsStore()

def build_router(repository) -> APIRouter:
    router = APIRouter(prefix="/api/v1/shipments/{shipment_id}/operations", tags=["operations"])
    active_store = PostgresOperationsStore(repository) if hasattr(repository, "engine") else store
    def shipment(shipment_id: UUID):
        item = repository.get_shipment(shipment_id)
        if not item: raise HTTPException(404, detail={"error": "not_found", "message": "Shipment was not found"})
        return item
    def refresh_operational_feasibility(shipment_id: UUID):
        plan = active_store.get_plan(shipment_id)
        if plan is None:
            # No operations schedule configured yet. Keep any feasibility
            # already stored (e.g. from the manual plan) instead of wiping
            # it to an empty unverifiable result on every record change.
            return repository.get_feasibility(shipment_id) or {
                "status": "unverifiable",
                "milestones": [],
                "dependencies": [],
                "critical_path": [],
                "assumptions": ["Operational records changed; configure and calculate a schedule to refresh feasibility."],
            }
        else:
            result = calculate_feasibility(
                active_store.list_records(shipment_id),
                date.fromisoformat(plan["planning_date"]),
                date.fromisoformat(plan["deadline"]),
                [date.fromisoformat(value) for value in plan["holidays"]],
            )
        repository.set_feasibility(shipment_id, result)
        return result
    def guard(fn):
        try: return fn()
        except OperationsError as exc:
            raise HTTPException(422, detail={"error": "operations_invalid", "message": str(exc)}) from exc
    @router.get("/records")
    def list_records(shipment_id: UUID):
        shipment(shipment_id); return {"items": active_store.list_records(shipment_id)}
    @router.post("/records", status_code=201)
    def create_record(shipment_id: UUID, payload: OperationalRecordCreate):
        shipment(shipment_id)
        with repository.transaction():
            record = guard(lambda: active_store.add_record(shipment_id, payload))
            refresh_operational_feasibility(shipment_id)
            repository.record_audit_event(shipment_id, "operational_record_created", new_value=record.model_dump(mode="json"))
        return record
    @router.post("/records/import-csv/preview")
    def preview_csv(shipment_id: UUID, payload: CsvImportRequest):
        shipment(shipment_id)
        return guard(lambda: active_store.preview_csv(shipment_id, payload.csv_text, payload.source))
    @router.post("/events", status_code=201)
    def create_event(shipment_id: UUID, payload: OperationalEventCreate):
        shipment(shipment_id)
        with repository.transaction():
            event = guard(lambda: active_store.create_event(shipment_id, payload))
            repository.record_audit_event(shipment_id, "operational_event_received", new_value=event.model_dump(mode="json"))
        return event
    @router.post("/events/ingest-email", status_code=201)
    async def ingest_email(shipment_id: UUID, file: UploadFile = File(...),
                           planning_date: date | None = Form(None), deadline: date | None = Form(None)):
        """Automatic ingestion: .eml/.txt supplier/buyer email -> PENDING event.
        No manual data entry; extraction is evidence-verified, human confirms."""
        shipment(shipment_id)
        name = file.filename or ""
        if not name.lower().endswith((".eml", ".txt")):
            raise HTTPException(422, detail={"error": "unsupported_email_file",
                "message": "Upload a .eml or .txt supplier/buyer email"})
        content = await file.read()
        if not content:
            raise HTTPException(422, detail={"error": "empty_file", "message": "Uploaded email is empty"})
        extracted = guard(lambda: extract_event(content, name, active_store.list_records(shipment_id),
                                                planning_date, deadline))
        with repository.transaction():
            event = guard(lambda: active_store.create_event(shipment_id, extracted["payload"]))
            repository.record_audit_event(shipment_id, "operational_event_email_ingested",
                                          new_value=event.model_dump(mode="json"))
        return {"event": event, "sender": extracted["sender"], "subject": extracted["subject"],
                "record_type": extracted["record_type"], "extraction": extracted["extraction"],
                "needs_review": True}
    @router.get("/public-feeds/status")
    def public_feeds_status(shipment_id: UUID):
        """Public-feed registry. Honest stub: sources listed, nothing fetched or
        invented; any future poll result lands as NEEDS_REVIEW, never auto-applied."""
        shipment(shipment_id)
        return {"checked_at": datetime.now(timezone.utc).isoformat(), "feeds": [
            {"name": "DGFT notifications", "source": "https://www.dgft.gov.in",
             "status": "NEEDS_REVIEW", "last_polled_at": None,
             "note": "Poller not yet enabled; no rule data is fabricated"},
            {"name": "CBIC customs notifications", "source": "https://www.cbic.gov.in",
             "status": "NEEDS_REVIEW", "last_polled_at": None,
             "note": "Poller not yet enabled; no rule data is fabricated"},
        ]}
    @router.get("/events")
    def list_events(shipment_id: UUID, status: str | None = None):
        shipment(shipment_id); return {"items": active_store.list_events(shipment_id, status)}
    @router.post("/events/{event_id}/confirm")
    def confirm_event(shipment_id: UUID, event_id: UUID):
        shipment(shipment_id)
        with repository.transaction():
            result = guard(lambda: active_store.confirm_event(shipment_id, event_id))
            if result["event"]["status"] == "CONFIRMED":
                refresh_operational_feasibility(shipment_id)
            repository.record_audit_event(shipment_id, "operational_event_confirmed", new_value=result)
        return result
    @router.post("/events/{event_id}/reject")
    def reject_event(shipment_id: UUID, event_id: UUID):
        shipment(shipment_id)
        event = guard(lambda: active_store.reject_event(shipment_id, event_id))
        repository.record_audit_event(shipment_id, "operational_event_rejected", new_value=event.model_dump(mode="json"))
        return event
    @router.post("/records/import-csv", status_code=201)
    def import_csv(shipment_id: UUID, payload: CsvImportRequest):
        shipment(shipment_id)
        with repository.transaction():
            items = guard(lambda: active_store.import_csv(shipment_id, payload.csv_text, payload.source))
            refresh_operational_feasibility(shipment_id)
            repository.record_audit_event(
                shipment_id,
                "operational_records_imported",
                new_value={"count": len(items), "source": payload.source},
            )
        return {"items": items, "source": payload.source}
    @router.post("/feasibility/calculate")
    def calculate(shipment_id: UUID, payload: ScheduleRequest):
        shipment(shipment_id)
        result = guard(lambda: calculate_feasibility(active_store.list_records(shipment_id), payload.planning_date, payload.deadline, payload.holidays))
        with repository.transaction():
            active_store.save_plan(shipment_id, payload.planning_date, payload.deadline, payload.holidays)
            repository.set_feasibility(shipment_id, result)
        return result
    @router.get("/graph")
    def graph(shipment_id: UUID):
        shipment(shipment_id)
        return guard(lambda: build_operational_graph(shipment_id, active_store.list_records(shipment_id), repository.get_feasibility(shipment_id)))
    @router.post("/simulate")
    def simulate(shipment_id: UUID, payload: SimulateRequest):
        shipment(shipment_id); return guard(lambda: active_store.simulate(shipment_id, payload))
    @router.post("/simulate/{simulation_id}/confirm")
    def confirm(shipment_id: UUID, simulation_id: str):
        shipment(shipment_id)
        with repository.transaction():
            report = guard(lambda: active_store.confirm_change_and_refresh(shipment_id, simulation_id))
            refresh_operational_feasibility(shipment_id)
            repository.record_audit_event(shipment_id, "operations_change_confirmed", new_value=report)
        return report
    @router.post("/simulate/{simulation_id}/cancel")
    def cancel(shipment_id: UUID, simulation_id: str):
        shipment(shipment_id); return guard(lambda: active_store.cancel_simulation(shipment_id, simulation_id))
    @router.get("/reports")
    def reports(shipment_id: UUID):
        shipment(shipment_id); return {"items": active_store.list_reports(shipment_id)}
    return router
