from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.ai import AIProviderError, AIProviderTransientError, DocumentAIProvider, build_ai_provider
from app.config import get_settings
from app.document_formats import (
    UNSUPPORTED_EXTRACTION_WARNINGS,
    UNSUPPORTED_UPLOAD_MESSAGE,
    UPLOAD_MIME_EXTENSIONS,
)
from app.domain.legacy_gate import evaluate_legacy_gate
from app.domain.feasibility import InvalidDependencyGraph, plan_feasibility
from app.domain.impact_graph import ImpactGraphError, build_impact_graph, trace_impacts
from app.domain.money import calculate_daily_penalty, parse_penalty_clause
from app.domain.tithi import replay_rules, tithi_findings
from app.domain.vachan import verify_quotation
from app.ingestion import (
    DocumentIngestionError,
    extract_verified_content,
    ingest_document_content,
)
from app.models import (
    Amendment,
    AmendmentDecision,
    Document,
    Evaluation,
    EvaluationRequest,
    FinancialExposure,
    FulfilmentReviewRequest,
    Finding,
    FeasibilityPlanInput,
    Obligation,
    PenaltyExposureRequest,
    Shipment,
    ShipmentCreate,
    ShipmentPatch,
    SourceReference,
    RuleReplayInput,
)
from app.persistence import build_repository
from app.modules.operations.router import build_router as build_operations_router
from app.storage import DocumentStorageError


settings = get_settings()
repository = build_repository(settings)
ai_provider: DocumentAIProvider | None = build_ai_provider(settings)

app = FastAPI(title="ExportSarthi API", version="0.1.11")
app.include_router(build_operations_router(repository))
app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in settings.cors_origins.split(",")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def evaluate_with_exposures(
    shipment: Shipment,
    evaluation_date: date | None = None,
    event_type: str | None = None,
) -> Evaluation:
    evaluation = evaluate_legacy_gate(shipment)
    exposures = repository.list_exposures(shipment.id)
    findings = {
        "blockers": [],
        "warnings": [],
        "unverifiable_items": [],
    }

    for obligation in repository.list_obligations(shipment.id):
        if obligation.confirmation_status != "confirmed":
            continue
        if obligation.applies_if and obligation.applies_if != {"context": "buyer_requirement"}:
            findings["unverifiable_items"].append(Finding(
                code="OBLIGATION_APPLICABILITY_UNVERIFIABLE",
                message=f"Applicability of confirmed obligation requires review: {obligation.requirement}",
                severity="unverifiable",
                basis=f"Source document {obligation.source.document_id}; applicability predicate is unresolved",
            ))
            continue
        if obligation.fulfilment_status == "satisfied":
            continue
        source_span = (
            f"characters {obligation.source.start_character}-{obligation.source.end_character}"
            if obligation.source.start_character is not None and obligation.source.end_character is not None
            else "source span unavailable"
        )
        if obligation.fulfilment_status == "unsatisfied":
            severity = obligation.severity.lower()
            target = "blockers" if severity == "block" else "warnings"
            findings[target].append(Finding(
                code="CONFIRMED_OBLIGATION_UNSATISFIED",
                message=f"Confirmed buyer obligation is not satisfied: {obligation.requirement}",
                severity="block" if target == "blockers" else "warning",
                basis=f"Source document {obligation.source.document_id}, {source_span}",
            ))
        else:
            findings["unverifiable_items"].append(Finding(
                code="CONFIRMED_OBLIGATION_UNVERIFIABLE",
                message=f"Fulfilment of confirmed buyer obligation requires evidence review: {obligation.requirement}",
                severity="unverifiable",
                basis=f"Source document {obligation.source.document_id}, {source_span}",
            ))

    feasibility = repository.get_feasibility(shipment.id)
    if feasibility is None:
        findings["unverifiable_items"].append(Finding(
            code="FEASIBILITY_NOT_CONFIGURED",
            message="Physical fulfilment feasibility has not been configured.",
            severity="unverifiable",
            basis="No user-provided schedule durations and dependencies are available",
        ))
    elif feasibility.get("status") == "infeasible":
        findings["blockers"].append(Finding(
            code="FEASIBILITY_INFEASIBLE",
            message="The configured physical fulfilment plan cannot meet its deadline.",
            severity="block",
            basis="Backward schedule contains one or more negative-slack milestones",
        ))
    elif feasibility.get("status") == "at_risk":
        findings["warnings"].append(Finding(
            code="FEASIBILITY_AT_RISK",
            message="The configured physical fulfilment plan depends on typical-duration assumptions.",
            severity="warning",
            basis="At least one task duration is labelled TYPICAL",
        ))
    elif feasibility.get("status") == "unverifiable":
        findings["unverifiable_items"].append(Finding(
            code="FEASIBILITY_UNVERIFIABLE",
            message="Physical fulfilment feasibility cannot be verified from the configured schedule.",
            severity="unverifiable",
            basis="One or more task durations are missing or unverifiable",
        ))

    rules = repository.list_statutory_rules()
    if evaluation_date is None:
        for rule in rules:
            findings["unverifiable_items"].append(Finding(
                code="TITHI_EVENT_DATE_REQUIRED",
                message=f"An explicit legally relevant event date is required to evaluate rule {rule.rule_name}.",
                severity="unverifiable",
                basis=f"{rule.notification_reference} · {rule.source_url}",
            ))
    else:
        tithi_items, _ = tithi_findings(rules, shipment, evaluation_date)
        findings["unverifiable_items"].extend(tithi_items)

    evaluation = evaluation.model_copy(update={
        "blockers": [*evaluation.blockers, *findings["blockers"]],
        "warnings": [*evaluation.warnings, *findings["warnings"]],
        "unverifiable_items": [*evaluation.unverifiable_items, *findings["unverifiable_items"]],
        "evaluation_date": evaluation_date,
        "event_type": event_type,
    })
    totals: dict[str, Decimal] = {}
    unpriced = 0
    for exposure in exposures:
        if exposure.exposure_type not in {"confirmed_exposure", "verified_incentive"}:
            if exposure.exposure_type == "unpriced_risk":
                unpriced += 1
            continue
        if exposure.amount is None:
            continue
        try:
            amount = Decimal(exposure.amount)
        except InvalidOperation:
            continue
        currency = exposure.currency or "UNSPECIFIED"
        totals[currency] = totals.get(currency, Decimal(0)) + amount
    if unpriced:
        evaluation = evaluation.model_copy(update={
            "warnings": [
                *evaluation.warnings,
                Finding(
                    code="UNPRICED_CONTRACTUAL_RISK",
                    message=f"{unpriced} contractual risk item(s) do not have enough explicit terms to price.",
                    severity="warning",
                    basis="Buyer source clauses; missing financial terms remain unpriced",
                ),
            ],
        })
    evaluation = evaluation.model_copy(update={
        "exposure_summary": {
            "totals_by_currency": {
                currency: (
                    format(amount, "f")
                    if "." in format(amount, "f")
                    else f"{amount:.2f}"
                )
                for currency, amount in totals.items()
            },
            "unpriced_risk_count": unpriced,
        },
    })
    verdict = (
        "not_ready" if evaluation.blockers
        else "needs_review" if evaluation.unverifiable_items
        else "ready_with_warnings" if evaluation.warnings
        else "ready_to_file"
    )
    return evaluation.model_copy(update={"verdict": verdict})


def shipment_impact_graph(shipment: Shipment, evaluation: Evaluation | None = None) -> dict:
    return build_impact_graph(
        shipment=shipment,
        documents=repository.list_documents(shipment.id),
        obligations=repository.list_obligations(shipment.id),
        amendments=repository.list_amendments(shipment.id),
        feasibility=repository.get_feasibility(shipment.id),
        rules=repository.list_statutory_rules(),
        exposures=repository.list_exposures(shipment.id),
        evaluation=evaluation or repository.latest_evaluation(shipment.id) or evaluate_with_exposures(shipment),
    )


def read_document_content(document_id: UUID) -> bytes | None:
    try:
        return repository.get_document_content(document_id)
    except DocumentStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "document_storage_unavailable", "message": str(exc)},
        ) from exc


@app.get("/api/v1/health")
def health():
    try:
        database = "connected" if repository.check_connection() else "not_configured"
    except SQLAlchemyError:
        database = "unavailable"
    try:
        storage = "connected" if repository.check_storage() else "not_configured"
    except DocumentStorageError:
        storage = "unavailable"
    return {
        "status": "degraded" if "unavailable" in {database, storage} else "ok",
        "service": "exportsarthi-fastapi",
        "version": "0.1.11",
        "database": database,
        "storage": storage,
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
    with repository.transaction():
        shipment = repository.update_shipment(shipment_id, payload.model_dump(exclude_unset=True))
        if not shipment:
            raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
        repository.add_evaluation(shipment_id, evaluate_with_exposures(shipment))
    return shipment


@app.get("/api/v1/shipments/{shipment_id}/workspace")
def get_workspace(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    evaluation = repository.latest_evaluation(shipment_id) or evaluate_with_exposures(shipment)
    return {
        "shipment": shipment,
        "documents": repository.list_documents(shipment_id),
        "extracted_facts": repository.list_extracted_facts(shipment_id),
        "obligations": repository.list_obligations(shipment_id),
        "amendments": repository.list_amendments(shipment_id),
        "feasibility": repository.get_feasibility(shipment_id) or {"status": "unverifiable", "milestones": [], "dependencies": [], "critical_path": [], "assumptions": ["No user-provided schedule durations are configured"]},
        "exposures": repository.list_exposures(shipment_id),
        "impact_graph": shipment_impact_graph(shipment, evaluation),
        "evaluation": evaluation,
    }


@app.post("/api/v1/shipments/{shipment_id}/evaluate")
def evaluate(shipment_id: UUID, payload: EvaluationRequest | None = None):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    evaluation = evaluate_with_exposures(
        shipment,
        payload.evaluation_date if payload else None,
        payload.event_type if payload else None,
    )
    return repository.add_evaluation(shipment_id, evaluation)


@app.get("/api/v1/shipments/{shipment_id}/feasibility")
def get_feasibility(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return repository.get_feasibility(shipment_id) or {
        "status": "unverifiable",
        "milestones": [],
        "dependencies": [],
        "critical_path": [],
        "assumptions": ["No user-provided schedule durations are configured"],
    }


@app.put("/api/v1/shipments/{shipment_id}/feasibility")
def set_feasibility(shipment_id: UUID, payload: FeasibilityPlanInput):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    try:
        result = plan_feasibility(payload)
    except InvalidDependencyGraph as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_dependency_graph", "message": str(exc)},
        ) from exc
    with repository.transaction():
        saved = repository.set_feasibility(shipment_id, result)
        repository.add_evaluation(shipment_id, evaluate_with_exposures(shipment))
    return saved


@app.post("/api/v1/shipments/{shipment_id}/tithi/replay")
def replay_tithi(shipment_id: UUID, payload: RuleReplayInput):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    rules = repository.list_statutory_rules()
    replay = replay_rules(rules, shipment, payload.event_date_from, payload.event_date_to)
    replay["evaluation_before"] = evaluate_with_exposures(
        shipment,
        payload.event_date_from,
        payload.event_type,
    )
    replay["evaluation_after"] = evaluate_with_exposures(
        shipment,
        payload.event_date_to,
        payload.event_type,
    )
    replay["event_type"] = payload.event_type
    return replay


@app.get("/api/v1/shipments/{shipment_id}/exposures")
def list_exposures(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return {"items": repository.list_exposures(shipment_id)}


@app.get("/api/v1/shipments/{shipment_id}/impact-graph")
def get_impact_graph(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return shipment_impact_graph(shipment)


@app.post("/api/v1/shipments/{shipment_id}/exposures", status_code=201)
def create_penalty_exposure(shipment_id: UUID, payload: PenaltyExposureRequest):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    obligation = next(
        (item for item in repository.list_obligations(shipment_id) if item.id == payload.obligation_id),
        None,
    )
    if not obligation:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Obligation was not found"})
    if obligation.confirmation_status != "confirmed":
        raise HTTPException(status_code=409, detail={"error": "obligation_not_confirmed", "message": "Only human-confirmed buyer clauses can be priced"})

    source_document = next(
        (item for item in repository.list_documents(shipment_id) if str(item.id) == obligation.source.document_id),
        None,
    )
    content = read_document_content(UUID(obligation.source.document_id))
    if content is None:
        raise HTTPException(status_code=422, detail={"error": "source_unavailable", "message": "Original clause source is unavailable"})
    if source_document is not None:
        try:
            ingestion = ingest_document_content(source_document, content, ai_provider=ai_provider, max_pdf_pages=settings.ai_max_pdf_pages)
        except DocumentIngestionError as exc:
            raise HTTPException(status_code=422, detail={"error": "source_unreadable", "message": str(exc)}) from exc
        except AIProviderError as exc:
            raise HTTPException(status_code=502, detail={"error": "ai_provider_error", "message": str(exc)}) from exc
        original_text = ingestion.full_text
    else:
        try:
            original_text = content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise HTTPException(status_code=422, detail={"error": "source_unreadable", "message": "Original clause source is not UTF-8 text"}) from exc
    clause = obligation.source.quoted_text
    if not verify_quotation(original_text, clause):
        raise HTTPException(status_code=422, detail={"error": "source_quote_mismatch", "message": "Stored penalty clause does not match the original source"})

    percentage, explicit_terms = parse_penalty_clause(clause)
    currency = shipment.currency
    amount = None
    exposure_type = "unpriced_risk"
    verification_status = "unverified"
    formula = "UNPRICED_RISK: explicit rate, daily basis, contract-value base, delay, or shipment amount is unresolved"
    if (
        explicit_terms
        and percentage is not None
        and payload.delay_days is not None
        and shipment.contract_value is not None
        and currency
    ):
        amount = calculate_daily_penalty(shipment.contract_value, percentage, payload.delay_days)
        if amount is not None:
            exposure_type = "confirmed_exposure"
            verification_status = "verified"
            formula = (
                f"Decimal({shipment.contract_value}) * Decimal({percentage}) / 100 * "
                f"{payload.delay_days}; delay_days provenance=USER_INPUT"
            )

    exposure = FinancialExposure(
        shipment_id=shipment_id,
        obligation_id=obligation.id,
        exposure_type=exposure_type,
        currency=currency,
        amount=amount,
        formula=formula,
        source=obligation.source,
        verification_status=verification_status,
        calculation_provenance="USER_INPUT" if payload.delay_days is not None else None,
    )
    with repository.transaction():
        saved = repository.add_exposure(shipment_id, exposure)
        repository.add_evaluation(shipment_id, evaluate_with_exposures(shipment))
    return saved


@app.post("/api/v1/shipments/{shipment_id}/documents", status_code=201)
async def upload_document(
    shipment_id: UUID,
    document_type: str = Form(...),
    file: UploadFile = File(...),
):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    if file.content_type not in UPLOAD_MIME_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail={
                "error": "unsupported_document",
                "message": UNSUPPORTED_UPLOAD_MESSAGE,
            },
        )
    max_upload_bytes = settings.max_upload_mb * 1024 * 1024
    content = await file.read(max_upload_bytes + 1)
    if len(content) == 0:
        raise HTTPException(status_code=422, detail={"error": "empty_file", "message": "Uploaded document is empty"})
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
    try:
        repository.add_document_with_content(shipment_id, document, content)
    except DocumentStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "document_storage_unavailable", "message": str(exc)},
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "document_metadata_unavailable", "message": "Document metadata could not be persisted"},
        ) from exc
    return document


@app.get("/api/v1/shipments/{shipment_id}/audit-events")
def list_audit_events(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return {"items": repository.list_audit_events(shipment_id)}


@app.post("/api/v1/shipments/{shipment_id}/documents/{document_id}/extract")
async def extract_document(shipment_id: UUID, document_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    document = next((item for item in repository.list_documents(shipment_id) if item.id == document_id), None)
    if not document:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Document was not found"})
    content = read_document_content(document_id)
    if content is None:
        raise HTTPException(status_code=422, detail={"error": "source_unavailable", "message": "Original document bytes are unavailable"})

    existing_facts = [
        fact
        for fact in repository.list_extracted_facts(shipment_id)
        if fact.source.document_id == str(document_id)
    ]
    existing_obligations = [
        obligation
        for obligation in repository.list_obligations(shipment_id)
        if obligation.source.document_id == str(document_id)
    ]
    if existing_facts or existing_obligations or document.processing_status == "extracted":
        status_value = document.processing_status if document.processing_status in {"extracted", "needs_review"} else "needs_review"
        return {
            "document_id": str(document_id),
            "status": status_value,
            "facts": existing_facts,
            "candidate_obligations": existing_obligations,
            "warnings": (
                ["Document was already processed; returning persisted proposals without creating duplicates."]
                if (existing_facts or existing_obligations)
                else []
            ),
        }

    try:
        ingestion, proposed_facts, proposed_obligations, has_amendment_signal = extract_verified_content(
            document,
            content,
            ai_provider=ai_provider,
            max_pdf_pages=settings.ai_max_pdf_pages,
        )
    except DocumentIngestionError as exc:
        with repository.transaction():
            repository.update_document_processing_status(shipment_id, document_id, "failed")
        raise HTTPException(
            status_code=422,
            detail={"error": "extraction_failed", "message": str(exc)},
        ) from exc
    except AIProviderTransientError as exc:
        with repository.transaction():
            repository.update_document_processing_status(shipment_id, document_id, "failed")
        raise HTTPException(
            status_code=503,
            detail={"error": "ai_provider_unavailable", "message": str(exc)},
        ) from exc
    except AIProviderError as exc:
        with repository.transaction():
            repository.update_document_processing_status(shipment_id, document_id, "failed")
        raise HTTPException(
            status_code=502,
            detail={"error": "ai_provider_error", "message": str(exc)},
        ) from exc

    if ingestion.unsupported or (ingestion.scanned_without_parser and not ingestion.segments):
        with repository.transaction():
            updated_document = repository.update_document_processing_status(
                shipment_id,
                document_id,
                "needs_review",
            )
            if not updated_document:
                raise HTTPException(
                    status_code=404,
                    detail={"error": "not_found", "message": "Document was not found"},
                )
        return {
            "document_id": str(document_id),
            "status": "unsupported_format",
            "facts": [],
            "candidate_obligations": [],
            "warnings": ingestion.warnings,
        }

    with repository.transaction():
        persisted_facts = [
            repository.add_extracted_fact(shipment_id, fact)
            for fact in proposed_facts
        ]
        candidate_obligations = [
            repository.add_obligation(shipment_id, obligation)
            for obligation in proposed_obligations
        ]
        next_status = (
            "needs_review"
            if (persisted_facts or candidate_obligations or ingestion.warnings)
            else "extracted"
        )
        updated_document = repository.update_document_processing_status(
            shipment_id,
            document_id,
            next_status,
        )
        if not updated_document:
            raise HTTPException(
                status_code=404,
                detail={"error": "not_found", "message": "Document was not found"},
            )
        if not any(item.source_document_id == document_id for item in repository.list_amendments(shipment_id)):
            amendment = create_amendment_candidate(
                shipment_id,
                document,
                ingestion.full_text,
                candidate_obligations,
                has_amendment_signal=has_amendment_signal,
            )
            if amendment:
                repository.add_amendment(shipment_id, amendment)
    return {
        "document_id": str(document_id),
        "status": next_status,
        "facts": persisted_facts,
        "candidate_obligations": candidate_obligations,
        "warnings": ingestion.warnings,
    }


def create_amendment_candidate(
    shipment_id: UUID,
    document: Document,
    original_text: str,
    candidates: list[Obligation],
    *,
    has_amendment_signal: bool = False,
) -> Amendment | None:
    import re

    has_keyword = bool(re.search(
        r"\b(amendment|revised|revision|supersed(?:e|es|ed)|change(?:d)? to|instead of)\b",
        original_text,
        re.IGNORECASE,
    ))
    if not has_amendment_signal and (document.document_type != "buyer_email" or not has_keyword):
        return None

    active = [
        item for item in repository.list_obligations(shipment_id)
        if item.source.document_id != str(document.id)
        and item.confirmation_status == "confirmed"
        and item.fulfilment_status != "not_applicable"
    ]
    changes = []
    targets = set()
    for candidate in candidates:
        prior = [
            item for item in active
            if item.obligation_type == candidate.obligation_type
            and item.requirement != candidate.requirement
        ]
        if prior:
            changes.append({
                "field": candidate.obligation_type,
                "prior_requirement": prior[0].requirement,
                "proposed_requirement": candidate.requirement,
                "prior_obligation_id": str(prior[0].id),
                "proposed_obligation_id": str(candidate.id),
                "ambiguous_prior": len(prior) > 1,
            })
            if len(prior) == 1:
                targets.add(prior[0].id)
    if not changes:
        changes = [{
            "field": candidate.obligation_type,
            "proposed_requirement": candidate.requirement,
            "proposed_obligation_id": str(candidate.id),
            "ambiguous_prior": False,
        } for candidate in candidates]

    candidate_target = next(iter(targets)) if len(targets) == 1 and not any(
        item["ambiguous_prior"] for item in changes
    ) else None
    return Amendment(
        source_document_id=document.id,
        received_at=document.uploaded_at,
        changed_fields=changes,
        candidate_supersession=candidate_target,
        resolution_status="proposed" if candidate_target else "needs_review",
    )


@app.get("/api/v1/shipments/{shipment_id}/obligations")
def list_obligations(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return {"items": repository.list_obligations(shipment_id)}


@app.get("/api/v1/shipments/{shipment_id}/amendments")
def list_amendments(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return {"items": repository.list_amendments(shipment_id)}


@app.post("/api/v1/shipments/{shipment_id}/amendments/{amendment_id}/resolve")
def resolve_amendment(shipment_id: UUID, amendment_id: UUID, payload: AmendmentDecision):
    amendment = repository.get_amendment(shipment_id, amendment_id)
    if not amendment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Amendment was not found"})

    with repository.transaction():
        affected_obligation_ids: list[str] = []
        if payload.decision == "confirm_supersession":
            if not amendment.candidate_supersession:
                raise HTTPException(
                    status_code=409,
                    detail={"error": "needs_review", "message": "Amendment has no unambiguous prior obligation to supersede"},
                )
            prior = repository.set_obligation_status(
                shipment_id,
                amendment.candidate_supersession,
                "superseded",
            )
            if not prior:
                raise HTTPException(status_code=409, detail={"error": "stale_amendment", "message": "Prior obligation no longer exists"})
            affected_obligation_ids.append(str(prior.id))
            for change in amendment.changed_fields:
                proposed_id = change.get("proposed_obligation_id")
                if proposed_id:
                    updated = repository.set_obligation_status(shipment_id, UUID(proposed_id), "confirmed")
                    if updated:
                        affected_obligation_ids.append(str(updated.id))
            updated_amendment = amendment.model_copy(update={
                "confirmed_supersession": amendment.candidate_supersession,
                "resolution_status": "confirmed",
            })
        elif payload.decision == "reject_supersession":
            updated_amendment = amendment.model_copy(update={"resolution_status": "rejected"})
        else:
            updated_amendment = amendment.model_copy(update={"resolution_status": "needs_review"})

        repository.update_amendment(
            shipment_id,
            updated_amendment,
            reviewer_note=payload.reviewer_note,
        )
        impacted_node_ids: list[str] = []
        impact_graph = None
        if affected_obligation_ids:
            shipment = repository.get_shipment(shipment_id)
            if shipment:
                repository.add_evaluation(shipment_id, evaluate_with_exposures(shipment))
                impact_graph = shipment_impact_graph(shipment)
                try:
                    impacted_node_ids = trace_impacts(
                        impact_graph,
                        [f"obligation:{affected_obligation_ids[0]}"],
                    )
                except ImpactGraphError as exc:
                    raise HTTPException(
                        status_code=409,
                        detail={"error": "impact_graph_invalid", "message": str(exc)},
                    ) from exc
    return {
        "amendment": updated_amendment,
        "affected_obligation_ids": affected_obligation_ids,
        "impacted_node_ids": impacted_node_ids,
        "impact_graph": impact_graph,
        "reevaluation_required": bool(affected_obligation_ids),
    }


@app.patch("/api/v1/shipments/{shipment_id}/obligations/{obligation_id}/decision")
def decide_obligation(shipment_id: UUID, obligation_id: UUID, payload: dict):
    decision = payload.get("decision")
    if decision not in {"confirm", "reject"}:
        raise HTTPException(status_code=422, detail={"error": "validation_error", "message": "Decision must be confirm or reject"})
    with repository.transaction():
        obligation = repository.update_obligation(
            shipment_id,
            obligation_id,
            decision,
            payload.get("reviewer_note"),
        )
        if not obligation:
            raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Obligation was not found"})
        shipment = repository.get_shipment(shipment_id)
        if shipment:
            repository.add_evaluation(shipment_id, evaluate_with_exposures(shipment))
    return obligation


@app.post("/api/v1/shipments/{shipment_id}/obligations/{obligation_id}/fulfilment-review")
def review_obligation_fulfilment(
    shipment_id: UUID,
    obligation_id: UUID,
    payload: FulfilmentReviewRequest,
):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    obligation = next(
        (item for item in repository.list_obligations(shipment_id) if item.id == obligation_id),
        None,
    )
    if not obligation:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Obligation was not found"})
    if obligation.confirmation_status != "confirmed":
        raise HTTPException(
            status_code=409,
            detail={"error": "obligation_not_confirmed", "message": "Only confirmed obligations can receive fulfilment review"},
        )

    evidence_document = next(
        (item for item in repository.list_documents(shipment_id) if item.id == payload.evidence_document_id),
        None,
    )
    if not evidence_document:
        raise HTTPException(status_code=404, detail={"error": "evidence_document_not_found", "message": "Evidence document was not found for this shipment"})
    unsupported_warning = UNSUPPORTED_EXTRACTION_WARNINGS.get(
        evidence_document.mime_type or ""
    )
    if unsupported_warning:
        raise HTTPException(
            status_code=422,
            detail={
                "error": "evidence_extraction_unavailable",
                "message": unsupported_warning,
            },
        )
    content = read_document_content(evidence_document.id)
    if content is None:
        raise HTTPException(status_code=422, detail={"error": "source_unavailable", "message": "Original evidence bytes are unavailable"})
    try:
        ingestion = ingest_document_content(
            evidence_document,
            content,
            ai_provider=ai_provider,
            max_pdf_pages=settings.ai_max_pdf_pages,
        )
    except DocumentIngestionError as exc:
        raise HTTPException(
            status_code=422,
            detail={"error": "evidence_unreadable", "message": str(exc)},
        ) from exc
    except AIProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail={"error": "ai_provider_error", "message": str(exc)},
        ) from exc

    if ingestion.unsupported or (ingestion.scanned_without_parser and not ingestion.segments):
        raise HTTPException(
            status_code=422,
            detail={
                "error": "evidence_extraction_unavailable",
                "message": ingestion.warnings[0] if ingestion.warnings else "Evidence document cannot be extracted",
            },
        )

    if (payload.start_character is None) != (payload.end_character is None):
        raise HTTPException(
            status_code=422,
            detail={"error": "invalid_evidence_span", "message": "Both character offsets must be provided together"},
        )
    if payload.start_character is not None and payload.end_character is not None:
        start = payload.start_character
        end = payload.end_character
        matched_segment = next(
            (
                seg for seg in ingestion.segments
                if end > start and seg.text[start:end] == payload.quoted_text
            ),
            None,
        )
        if matched_segment is None:
            raise HTTPException(
                status_code=422,
                detail={"error": "evidence_quote_mismatch", "message": "Quoted evidence does not match the original text at the supplied span"},
            )
        evidence = SourceReference(
            document_id=str(evidence_document.id),
            page_number=matched_segment.page_number,
            start_character=start,
            end_character=end,
            quoted_text=payload.quoted_text,
            location_label=matched_segment.location_label,
        )
    else:
        all_hits: list[tuple] = []
        for seg in ingestion.segments:
            cursor = 0
            while True:
                found = seg.text.find(payload.quoted_text, cursor)
                if found < 0:
                    break
                all_hits.append((seg, found))
                cursor = found + 1
        if not all_hits:
            raise HTTPException(
                status_code=422,
                detail={"error": "evidence_quote_mismatch", "message": "Quoted evidence does not match the original document"},
            )
        if len(all_hits) > 1:
            raise HTTPException(
                status_code=409,
                detail={"error": "evidence_span_ambiguous", "message": "Repeated evidence quotation requires exact character offsets"},
            )
        matched_segment, start = all_hits[0]
        evidence = SourceReference(
            document_id=str(evidence_document.id),
            page_number=matched_segment.page_number,
            start_character=start,
            end_character=start + len(payload.quoted_text),
            quoted_text=payload.quoted_text,
            location_label=matched_segment.location_label,
        )
    with repository.transaction():
        reviewed = repository.review_obligation_fulfilment(
            shipment_id,
            obligation_id,
            payload.status,
            evidence,
            datetime.now(timezone.utc),
            payload.reviewer_note,
        )
        if not reviewed:
            raise HTTPException(status_code=404, detail={"error": "obligation_not_found", "message": "Obligation was not found"})
        repository.add_evaluation(shipment_id, evaluate_with_exposures(shipment))
    return reviewed
