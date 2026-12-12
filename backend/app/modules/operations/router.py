from uuid import UUID
from fastapi import APIRouter, HTTPException
from .engine import OperationsError, build_operational_graph, calculate_feasibility
from .models import CsvImportRequest, OperationalEventCreate, OperationalRecordCreate, ScheduleRequest, SimulateRequest
from .store import OperationsStore

store = OperationsStore()

def build_router(repository) -> APIRouter:
    router = APIRouter(prefix="/api/v1/shipments/{shipment_id}/operations", tags=["operations"])
    def shipment(shipment_id: UUID):
        item = repository.get_shipment(shipment_id)
        if not item: raise HTTPException(404, detail={"error": "not_found", "message": "Shipment was not found"})
        return item
    def guard(fn):
        try: return fn()
        except OperationsError as exc:
            raise HTTPException(422, detail={"error": "operations_invalid", "message": str(exc)}) from exc
    @router.get("/records")
    def list_records(shipment_id: UUID):
        shipment(shipment_id); return {"items": store.list_records(shipment_id)}
    @router.post("/records", status_code=201)
    def create_record(shipment_id: UUID, payload: OperationalRecordCreate):
        shipment(shipment_id)
        record = guard(lambda: store.add_record(shipment_id, payload))
        repository.record_audit_event(shipment_id, "operational_record_created", new_value=record.model_dump(mode="json"))
        return record
    @router.post("/records/import-csv/preview")
    def preview_csv(shipment_id: UUID, payload: CsvImportRequest):
        shipment(shipment_id)
        return guard(lambda: store.preview_csv(shipment_id, payload.csv_text, payload.source))
    @router.post("/events", status_code=201)
    def create_event(shipment_id: UUID, payload: OperationalEventCreate):
        shipment(shipment_id)
        event = guard(lambda: store.create_event(shipment_id, payload))
        repository.record_audit_event(shipment_id, "operational_event_received", new_value=event.model_dump(mode="json"))
        return event
    @router.get("/events")
    def list_events(shipment_id: UUID, status: str | None = None):
        shipment(shipment_id); return {"items": store.list_events(shipment_id, status)}
    @router.post("/events/{event_id}/confirm")
    def confirm_event(shipment_id: UUID, event_id: UUID):
        shipment(shipment_id)
        result = guard(lambda: store.confirm_event(shipment_id, event_id))
        repository.record_audit_event(shipment_id, "operational_event_confirmed", new_value=result)
        return result
    @router.post("/events/{event_id}/reject")
    def reject_event(shipment_id: UUID, event_id: UUID):
        shipment(shipment_id)
        event = guard(lambda: store.reject_event(shipment_id, event_id))
        repository.record_audit_event(shipment_id, "operational_event_rejected", new_value=event.model_dump(mode="json"))
        return event
    @router.post("/records/import-csv", status_code=201)
    def import_csv(shipment_id: UUID, payload: CsvImportRequest):
        shipment(shipment_id)
        items = guard(lambda: store.import_csv(shipment_id, payload.csv_text, payload.source))
        return {"items": items, "source": payload.source}
    @router.post("/feasibility/calculate")
    def calculate(shipment_id: UUID, payload: ScheduleRequest):
        shipment(shipment_id)
        result = guard(lambda: calculate_feasibility(store.list_records(shipment_id), payload.planning_date, payload.deadline, payload.holidays))
        repository.set_feasibility(shipment_id, result)
        return result
    @router.get("/graph")
    def graph(shipment_id: UUID):
        shipment(shipment_id)
        return guard(lambda: build_operational_graph(shipment_id, store.list_records(shipment_id), repository.get_feasibility(shipment_id)))
    @router.post("/simulate")
    def simulate(shipment_id: UUID, payload: SimulateRequest):
        shipment(shipment_id); return guard(lambda: store.simulate(shipment_id, payload))
    @router.post("/simulate/{simulation_id}/confirm")
    def confirm(shipment_id: UUID, simulation_id: str):
        shipment(shipment_id)
        report = guard(lambda: store.confirm_change_and_refresh(shipment_id, simulation_id))
        repository.record_audit_event(shipment_id, "operations_change_confirmed", new_value=report)
        return report
    @router.post("/simulate/{simulation_id}/cancel")
    def cancel(shipment_id: UUID, simulation_id: str):
        shipment(shipment_id); return guard(lambda: store.cancel_simulation(shipment_id, simulation_id))
    @router.get("/reports")
    def reports(shipment_id: UUID):
        shipment(shipment_id); return {"items": store.list_reports(shipment_id)}
    return router
