from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Query
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.domain.legacy_gate import evaluate_legacy_gate
from app.domain.vachan import propose_obligations
from app.models import (
    Document,
    Evaluation,
    Obligation,
    Shipment,
    ShipmentCreate,
    ShipmentPatch,
)
from app.repository import InMemoryRepository


settings = get_settings()
repository = InMemoryRepository()

app = FastAPI(title="ExportSarthi API", version="0.1.2")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/v1/health")
def health():
    database = "unavailable" if settings.supabase_db_url else "not_configured"
    if settings.demo_mode and not settings.supabase_db_url:
        database = "not_configured"
    return {
        "status": "ok",
        "service": "exportsarthi-fastapi",
        "version": "0.1.2",
        "database": database,
    }


@app.get("/api/v1/shipments")
def list_shipments(search: str | None = Query(default=None), limit: int = Query(default=20, ge=1, le=100)):
    return {"items": repository.list_shipments(search=search, limit=limit)}


@app.post("/api/v1/shipments", status_code=201)
def create_shipment(payload: ShipmentCreate):
    now = datetime.now(timezone.utc)
    shipment = Shipment(id=uuid4(), created_at=now, updated_at=now, **payload.model_dump())
    return repository.create_shipment(shipment)


@app.get("/api/v1/shipments/{shipment_id}")
def get_shipment(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return shipment


@app.patch("/api/v1/shipments/{shipment_id}")
def update_shipment(shipment_id: UUID, payload: ShipmentPatch):
    shipment = repository.update_shipment(shipment_id, payload.model_dump(exclude_unset=True))
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return shipment


@app.get("/api/v1/shipments/{shipment_id}/workspace")
def get_workspace(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    evaluation = repository.latest_evaluation(shipment_id) or evaluate_legacy_gate(shipment)
    return {
        "shipment": shipment,
        "documents": repository.list_documents(shipment_id),
        "obligations": repository.list_obligations(shipment_id),
        "amendments": [],
        "feasibility": {"status": "unverifiable", "milestones": [], "dependencies": [], "critical_path": [], "assumptions": ["No Supabase or user-defined planning inputs are configured"]},
        "exposures": [],
        "impact_graph": {"nodes": [], "edges": []},
        "evaluation": evaluation,
    }


@app.post("/api/v1/shipments/{shipment_id}/evaluate")
def evaluate(shipment_id: UUID, payload: dict | None = None):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    evaluation = evaluate_legacy_gate(shipment)
    return repository.add_evaluation(shipment_id, evaluation)


@app.post("/api/v1/shipments/{shipment_id}/documents", status_code=201)
async def upload_document(
    shipment_id: UUID,
    document_type: str = Form(...),
    file: UploadFile = File(...),
):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    allowed_types = {
        "text/plain": ".txt",
        "text/csv": ".csv",
        "message/rfc822": ".eml",
        "application/pdf": ".pdf",
    }
    if file.content_type not in allowed_types:
        raise HTTPException(status_code=415, detail={"error": "unsupported_document", "message": "Unsupported file type"})
    max_upload_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read(max_upload_bytes + 1)
    if len(content) > max_upload_bytes:
        raise HTTPException(status_code=413, detail={"error": "file_too_large", "message": "File exceeds configured size limit"})

    now = datetime.now(timezone.utc)
    document = Document(
        id=uuid4(),
        document_type=document_type,
        filename=Path(file.filename or "upload").name,
        mime_type=file.content_type,
        processing_status="uploaded",
        uploaded_at=now,
    )
    repository.add_document(shipment_id, document)
    repository.store_document_content(document.id, content)
    return document


@app.post("/api/v1/shipments/{shipment_id}/documents/{document_id}/extract")
async def extract_document(shipment_id: UUID, document_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    document = next((item for item in repository.list_documents(shipment_id) if item.id == document_id), None)
    if not document:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Document was not found"})
    content = repository.get_document_content(document_id)
    if content is None:
        raise HTTPException(status_code=422, detail={"error": "source_unavailable", "message": "Original document bytes are unavailable"})
    if document.mime_type == "application/pdf":
        return {
            "document_id": str(document_id),
            "status": "needs_review",
            "facts": [],
            "candidate_obligations": [],
            "warnings": ["PDF text/layout extraction is not configured; no facts were inferred."],
        }
    try:
        original_text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "extraction_failed", "message": "Document is not valid UTF-8 text"},
        ) from exc

    existing = [
        obligation
        for obligation in repository.list_obligations(shipment_id)
        if obligation.source.document_id == str(document_id)
    ]
    if existing:
        candidate_obligations = existing
    else:
        candidate_obligations = [
            repository.add_obligation(shipment_id, obligation)
            for obligation in propose_obligations(document_id, original_text)
        ]
    return {
        "document_id": str(document_id),
        "status": "needs_review" if candidate_obligations else "extracted",
        "facts": [],
        "candidate_obligations": candidate_obligations,
        "warnings": [],
    }


@app.get("/api/v1/shipments/{shipment_id}/obligations")
def list_obligations(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return {"items": repository.list_obligations(shipment_id)}


@app.patch("/api/v1/shipments/{shipment_id}/obligations/{obligation_id}/decision")
def decide_obligation(shipment_id: UUID, obligation_id: UUID, payload: dict):
    decision = payload.get("decision")
    if decision not in {"confirm", "reject"}:
        raise HTTPException(status_code=422, detail={"error": "validation_error", "message": "Decision must be confirm or reject"})
    obligation = repository.update_obligation(
        shipment_id,
        obligation_id,
        decision,
        payload.get("reviewer_note"),
    )
    if not obligation:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Obligation was not found"})
    return obligation
