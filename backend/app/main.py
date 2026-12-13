from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Query, Response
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
from app.domain.money import calculate_daily_penalty, has_penalty_clause, parse_penalty_clause
from app.domain.tithi import replay_rules, rule_status_for_shipment, tithi_findings
from app.domain.vachan import propose_obligations, verify_quotation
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
    IncentiveCalculationRequest,
    IncentiveSchedule,
    IncentiveScheduleReviewRequest,
    NotificationImportRequest,
    Obligation,
    PenaltyExposureRequest,
    RuleReviewRequest,
    Shipment,
    ShipmentCreate,
    ShipmentPatch,
    SourceReference,
    RuleReplayInput,
    StatutoryRule,
)
from app.persistence import build_repository
from app.modules.operations.router import build_router as build_operations_router
from app.modules.vachan_amendments.dependencies import build_vachan_service
from app.modules.vachan_amendments.router import create_vachan_router
from app.storage import DocumentStorageError
from app.modules.regulatory_finance.incentives import calculate_incentive
from app.modules.regulatory_finance.penalties import calculate_penalty, combine_penalties


settings = get_settings()
repository = build_repository(settings)
ai_provider: DocumentAIProvider | None = build_ai_provider(settings)

app = FastAPI(title="ExportSarthi API", version="0.2.0")
app.include_router(build_operations_router(repository))
# Build once: in DEMO_MODE the Vachan repository keeps processing/version state
# in memory; rebuilding per request loses it and extract 404s after upload.
vachan_service = build_vachan_service(repository)
app.include_router(create_vachan_router(lambda: vachan_service), prefix="/api/v1")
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

    rules = [
        rule for rule in repository.list_statutory_rules()
        if rule.review_status != "rejected"
    ]
    if not rules:
        tithi_items, _ = tithi_findings([], shipment, evaluation_date or date.min)
        findings["unverifiable_items"].extend(tithi_items)
    elif evaluation_date is None:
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
    unverified_incentives = 0
    not_eligible_incentives = 0
    for exposure in exposures:
        if exposure.exposure_type not in {"confirmed_exposure", "verified_incentive"}:
            if exposure.exposure_type == "unpriced_risk":
                unpriced += 1
            elif exposure.exposure_type == "unverified_incentive":
                unverified_incentives += 1
            elif exposure.exposure_type == "not_eligible":
                not_eligible_incentives += 1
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
    if unverified_incentives:
        evaluation = evaluation.model_copy(update={
            "warnings": [
                *evaluation.warnings,
                Finding(
                    code="UNVERIFIED_INCENTIVE",
                    message=f"{unverified_incentives} incentive item(s) lack an approved applicable schedule.",
                    severity="warning",
                    basis="An unverified or non-applicable incentive is not included in monetary totals",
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
            "unverified_incentive_count": unverified_incentives,
            "not_eligible_incentive_count": not_eligible_incentives,
        },
    })
    verdict = (
        "not_ready" if evaluation.blockers
        else "needs_review" if evaluation.unverifiable_items
        else "ready_with_warnings" if evaluation.warnings
        else "ready_to_file"
    )
    return evaluation.model_copy(update={"verdict": verdict})


def shipment_impact_graph(
    shipment: Shipment,
    evaluation: Evaluation | None = None,
    *,
    documents=None,
    obligations=None,
    amendments=None,
    feasibility=None,
    exposures=None,
    rules=None,
) -> dict:
    return build_impact_graph(
        shipment=shipment,
        documents=documents if documents is not None else repository.list_documents(shipment.id),
        obligations=obligations if obligations is not None else repository.list_obligations(shipment.id),
        amendments=amendments if amendments is not None else repository.list_amendments(shipment.id),
        feasibility=feasibility if feasibility is not None else repository.get_feasibility(shipment.id),
        rules=rules if rules is not None else repository.list_statutory_rules(),
        exposures=exposures if exposures is not None else repository.list_exposures(shipment.id),
        evaluation=evaluation or repository.latest_evaluation(shipment.id) or evaluate_with_exposures(shipment),
    )


def read_document_content(document_id: UUID) -> bytes | None:
    try:
        content = repository.get_document_content(document_id)
        if content is not None:
            return content
        return vachan_service.repository.get_document_content(document_id)
    except DocumentStorageError as exc:
        raise HTTPException(
            status_code=503,
            detail={"error": "document_storage_unavailable", "message": str(exc)},
        ) from exc


def regulatory_source_url_is_official(source_url: str) -> bool:
    parsed = urlparse(source_url)
    if parsed.scheme != "https" or not parsed.hostname:
        return False
    allowed_hosts = {
        host.casefold()
        for source in repository.list_regulatory_sources()
        for host in source.official_hosts
    }
    return parsed.hostname.casefold() in allowed_hosts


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
        "version": "0.2.0",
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


@app.delete("/api/v1/shipments/{shipment_id}", status_code=204)
def delete_shipment(shipment_id: UUID):
    if not repository.delete_shipment(shipment_id):
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    return None


@app.get("/api/v1/shipments/{shipment_id}/workspace")
def get_workspace(shipment_id: UUID):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    # Each repository call is a round trip to the database; fetch the
    # independent collections concurrently so the workspace loads in
    # roughly one round trip instead of seven sequential ones.
    with ThreadPoolExecutor(max_workers=8) as pool:
        futures = {
            "evaluation": pool.submit(repository.latest_evaluation, shipment_id),
            "documents": pool.submit(repository.list_documents, shipment_id),
            "extracted_facts": pool.submit(repository.list_extracted_facts, shipment_id),
            "obligations": pool.submit(repository.list_obligations, shipment_id),
            "amendments": pool.submit(repository.list_amendments, shipment_id),
            "feasibility": pool.submit(repository.get_feasibility, shipment_id),
            "exposures": pool.submit(repository.list_exposures, shipment_id),
            "rules": pool.submit(repository.list_statutory_rules),
        }
        fetched = {name: future.result() for name, future in futures.items()}
    evaluation = fetched["evaluation"] or evaluate_with_exposures(shipment)
    documents = fetched["documents"]
    obligations = fetched["obligations"]
    amendments = fetched["amendments"]
    feasibility = fetched["feasibility"]
    exposures = fetched["exposures"]
    return {
        "shipment": shipment,
        "documents": documents,
        "extracted_facts": fetched["extracted_facts"],
        "obligations": obligations,
        "amendments": amendments,
        "feasibility": feasibility or {"status": "unverifiable", "milestones": [], "dependencies": [], "critical_path": [], "assumptions": ["No user-provided schedule durations are configured"]},
        "exposures": exposures,
        "impact_graph": shipment_impact_graph(
            shipment,
            evaluation,
            documents=documents,
            obligations=obligations,
            amendments=amendments,
            feasibility=feasibility,
            exposures=exposures,
            rules=fetched["rules"],
        ),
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


@app.get("/api/v1/regulatory/sources")
def list_regulatory_sources():
    return {"items": repository.list_regulatory_sources()}


@app.get("/api/v1/regulatory/rules")
def list_regulatory_rules():
    return {"items": repository.list_statutory_rules()}


@app.post("/api/v1/regulatory/notifications/import", status_code=201)
def import_regulatory_notification(
    payload: NotificationImportRequest,
    response: Response,
):
    source_url = str(payload.source_url)
    if not regulatory_source_url_is_official(source_url):
        raise HTTPException(
            status_code=422,
            detail={
                "error": "unregistered_regulatory_source",
                "message": "Notification sources must use HTTPS on a registered official authority host.",
            },
        )
    existing = next(
        (
            rule
            for rule in repository.list_statutory_rules()
            if rule.notification_reference.casefold() == payload.notification_reference.casefold()
            and str(rule.source_url) == source_url
        ),
        None,
    )
    if existing:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "duplicate_notification",
                "message": f"Notification already imported as rule {existing.id}.",
            },
        )
    if repository.get_statutory_rule(payload.id):
        raise HTTPException(
            status_code=409,
            detail={"error": "duplicate_rule_id", "message": "Rule IDs cannot be reused for a different notification."},
        )

    previous = None
    version_number = 1
    if payload.previous_version_id:
        previous = repository.get_statutory_rule(payload.previous_version_id)
        if previous is None:
            raise HTTPException(status_code=404, detail={"error": "previous_rule_not_found"})
        if previous.rule_family_id != payload.rule_family_id:
            raise HTTPException(
                status_code=422,
                detail={"error": "rule_family_mismatch", "message": "Previous rule must belong to this version family."},
            )
        version_number = previous.version_number + 1
    elif any(
        rule.rule_family_id == payload.rule_family_id
        for rule in repository.list_statutory_rules()
    ):
        raise HTTPException(
            status_code=409,
            detail={"error": "previous_version_required", "message": "Existing rule families require an explicit previous version."},
        )

    if payload.supersedes_rule_id and repository.get_statutory_rule(payload.supersedes_rule_id) is None:
        raise HTTPException(status_code=404, detail={"error": "superseded_rule_not_found"})

    rule = StatutoryRule(
        id=payload.id,
        rule_family_id=payload.rule_family_id,
        version_number=version_number,
        previous_version_id=payload.previous_version_id,
        supersedes_rule_id=payload.supersedes_rule_id,
        rule_name=payload.rule_name,
        jurisdiction=payload.jurisdiction,
        hs_code_scope=payload.hs_code_scope,
        destination_scope=payload.destination_scope,
        publication_date=payload.publication_date,
        effective_from=payload.effective_from,
        effective_to=payload.effective_to,
        source_url=payload.source_url,
        notification_reference=payload.notification_reference,
        verified_on=payload.verified_on,
        requirement=payload.requirement,
        conditions=payload.conditions,
        source_excerpt=payload.source_excerpt,
        evidence_required=payload.evidence_required,
        source_status="unverified",
        review_status="proposed",
    )
    saved = repository.add_statutory_rule(rule)
    response.status_code = 201
    return saved


@app.get("/api/v1/regulatory/rules/{rule_id}/versions")
def list_regulatory_rule_versions(rule_id: str):
    rule = repository.get_statutory_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Regulatory rule was not found"})
    family_id = rule.rule_family_id or rule.id
    versions = sorted(
        (
            item
            for item in repository.list_statutory_rules()
            if (item.rule_family_id or item.id) == family_id
        ),
        key=lambda item: item.version_number,
    )
    return {"rule_family_id": family_id, "items": versions}


@app.post("/api/v1/regulatory/rules/{rule_id}/review")
def review_regulatory_rule(rule_id: str, payload: RuleReviewRequest):
    rule = repository.get_statutory_rule(rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Regulatory rule was not found"})
    if payload.decision == "approve" and not (
        payload.source_verified or payload.source_status == "verified"
    ):
        raise HTTPException(
            status_code=422,
            detail={"error": "source_verification_required", "message": "An official primary source must be verified before activation."},
        )
    source_status = payload.source_status or (
        "verified" if payload.source_verified else rule.source_status
    )
    if payload.decision == "approve" and source_status != "verified":
        raise HTTPException(
            status_code=422,
            detail={"error": "source_verification_required", "message": "Only verified rule sources can be activated."},
        )
    effective_from = payload.effective_from or rule.effective_from
    effective_to = payload.effective_to if payload.effective_to is not None else rule.effective_to
    if payload.decision == "approve" and effective_from is None:
        raise HTTPException(
            status_code=422,
            detail={"error": "effective_date_required", "message": "Human review must provide the legally applicable effective-from date."},
        )
    updated = StatutoryRule.model_validate({
        **rule.model_dump(mode="python"),
        "effective_from": effective_from,
        "effective_to": effective_to,
        "conditions": payload.conditions if payload.conditions is not None else rule.conditions,
        "source_status": source_status,
        "review_status": {
            "approve": "approved",
            "reject": "rejected",
            "needs_review": "needs_review",
        }[payload.decision],
        "reviewer_id": payload.reviewer_id.strip(),
        "reviewer_note": payload.reviewer_note,
    })
    with repository.transaction():
        saved = repository.add_statutory_rule(updated)
        repository.record_audit_event(
            None,
            "statutory_rule_reviewed",
            previous_value=rule.model_dump(mode="json"),
            new_value=saved.model_dump(mode="json"),
            actor=payload.reviewer_id.strip(),
        )

    affected = []
    shipments = repository.list_shipments(limit=1001)
    if saved.review_status == "approved" and saved.effective_from:
        rule_versions = repository.list_statutory_rules()
        for shipment in shipments:
            status = rule_status_for_shipment(
                saved,
                shipment,
                saved.effective_from,
                rule_versions=rule_versions,
            )
            if status != "not_applicable":
                affected.append({
                    "shipment_id": str(shipment.id),
                    "shipment_reference": shipment.shipment_reference,
                    "status_at_effective_from": status,
                })
    return {
        "rule": saved,
        "affected_shipments": affected[:1000],
        "truncated": len(shipments) > 1000,
        "reevaluation_required": bool(affected),
    }


@app.get("/api/v1/regulatory/incentive-schedules")
def list_incentive_schedules():
    return {"items": repository.list_incentive_schedules()}


@app.post("/api/v1/regulatory/incentive-schedules", status_code=201)
def import_incentive_schedule(payload: IncentiveSchedule):
    source_urls = [str(payload.source_url), *map(str, payload.supporting_source_urls)]
    if any(not regulatory_source_url_is_official(source_url) for source_url in source_urls):
        raise HTTPException(
            status_code=422,
            detail={
                "error": "unregistered_regulatory_source",
                "message": "Schedule sources must use HTTPS on registered official authority hosts.",
            },
        )
    duplicate = next(
        (
            schedule
            for schedule in repository.list_incentive_schedules()
            if schedule.id == payload.id
            or (
                schedule.notification_reference.casefold() == payload.notification_reference.casefold()
                and schedule.scheme == payload.scheme
                and schedule.hs_code_scope == payload.hs_code_scope
            )
        ),
        None,
    )
    if duplicate:
        raise HTTPException(
            status_code=409,
            detail={
                "error": "duplicate_schedule_import",
                "message": f"Schedule is already registered as {duplicate.id}.",
            },
        )
    proposed = payload.model_copy(update={
        "source_status": "unverified",
        "review_status": "proposed",
        "reviewer_id": None,
        "reviewer_note": None,
    })
    return repository.add_incentive_schedule(proposed)


@app.post("/api/v1/regulatory/incentive-schedules/{schedule_id}/review")
def review_incentive_schedule(schedule_id: str, payload: IncentiveScheduleReviewRequest):
    schedule = next(
        (item for item in repository.list_incentive_schedules() if item.id == schedule_id),
        None,
    )
    if schedule is None:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Incentive schedule was not found"})
    if payload.decision == "approve" and not (
        payload.source_verified or payload.source_status == "verified"
    ):
        raise HTTPException(
            status_code=422,
            detail={"error": "source_verification_required", "message": "A verified primary schedule must be reviewed before activation."},
        )
    source_status = payload.source_status or (
        "verified" if payload.source_verified else schedule.source_status
    )
    if payload.decision == "approve" and source_status != "verified":
        raise HTTPException(
            status_code=422,
            detail={"error": "source_verification_required", "message": "Only verified schedule sources can be activated."},
        )
    updated = IncentiveSchedule.model_validate({
        **schedule.model_dump(mode="python"),
        "source_status": source_status,
        "review_status": {
            "approve": "approved",
            "reject": "rejected",
            "needs_review": "needs_review",
        }[payload.decision],
        "reviewer_id": payload.reviewer_id.strip(),
        "reviewer_note": payload.reviewer_note,
    })
    return repository.update_incentive_schedule(updated)


@app.post("/api/v1/shipments/{shipment_id}/exposures/incentives", status_code=201)
def calculate_shipment_incentive(
    shipment_id: UUID,
    payload: IncentiveCalculationRequest,
):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    result = calculate_incentive(
        repository.list_incentive_schedules(),
        shipment,
        scheme=payload.scheme,
        event_date=payload.event_date,
        export_type=payload.export_type,
        fob_value_inr=payload.fob_value_inr,
        quantity_kg=payload.quantity_kg,
        other_schemes=payload.other_schemes,
    )
    exposure = FinancialExposure(
        shipment_id=shipment.id,
        exposure_type=result["status"],
        currency=result.get("currency"),
        amount=result.get("amount"),
        formula=result.get("formula") or f"{result['status'].upper()}: {result.get('reason', 'Schedule unavailable')}",
        source_url=result.get("source_url"),
        notification_reference=result.get("notification_reference"),
        schedule_id=result.get("schedule_id"),
        source_verified_on=result.get("source_verified_on"),
        status_reason=result.get("reason"),
        verification_status="verified" if result["status"] == "verified_incentive" else result["status"],
        calculation_provenance=(
            f"USER_INPUT: event_date={payload.event_date}; export_type={payload.export_type}; "
            f"FOB_INR={payload.fob_value_inr}; quantity_kg={payload.quantity_kg}"
        ),
    )
    with repository.transaction():
        saved = repository.add_exposure(shipment_id, exposure)
        repository.add_evaluation(shipment_id, evaluate_with_exposures(shipment))
    return saved


@app.post("/api/v1/shipments/{shipment_id}/tithi/replay")
def replay_tithi(shipment_id: UUID, payload: RuleReplayInput):
    shipment = repository.get_shipment(shipment_id)
    if not shipment:
        raise HTTPException(status_code=404, detail={"error": "not_found", "message": "Shipment was not found"})
    rules = [
        rule for rule in repository.list_statutory_rules()
        if rule.review_status != "rejected"
    ]
    replay = replay_rules(rules, shipment, payload.event_date_from, payload.event_date_to)
    with ThreadPoolExecutor(max_workers=2) as pool:
        before = pool.submit(
            evaluate_with_exposures, shipment, payload.event_date_from, payload.event_type
        )
        after = pool.submit(
            evaluate_with_exposures, shipment, payload.event_date_to, payload.event_type
        )
        replay["evaluation_before"] = before.result()
        replay["evaluation_after"] = after.result()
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
    if payload.terms is not None or payload.additional_clauses:
        if payload.terms is None:
            raise HTTPException(
                status_code=422,
                detail={"error": "primary_penalty_terms_required", "message": "The primary confirmed clause requires reviewed terms."},
            )
        clauses = [(obligation, payload.terms, payload.delay_days)]
        for additional in payload.additional_clauses:
            additional_obligation = next(
                (
                    item
                    for item in repository.list_obligations(shipment_id)
                    if item.id == additional.obligation_id
                ),
                None,
            )
            if additional_obligation is None:
                raise HTTPException(status_code=404, detail={"error": "additional_obligation_not_found"})
            if additional_obligation.confirmation_status != "confirmed":
                raise HTTPException(
                    status_code=409,
                    detail={"error": "obligation_not_confirmed", "message": "Every priced clause must be human-confirmed."},
                )
            clauses.append((additional_obligation, additional.terms, additional.delay_days))

        source_references = []
        calculated_amounts = []
        formula_parts = []
        currencies = set()
        for clause_obligation, terms, delay_days in clauses:
            if not has_penalty_clause(clause_obligation.source.quoted_text):
                raise HTTPException(
                    status_code=422,
                    detail={
                        "error": "not_penalty_clause",
                        "message": (
                            "This confirmed obligation is not a penalty clause. "
                            "A delivery date alone cannot be priced as a financial penalty."
                        ),
                    },
                )
            clause_document_id = UUID(clause_obligation.source.document_id)
            content = read_document_content(clause_document_id)
            if content is None:
                raise HTTPException(status_code=422, detail={"error": "source_unavailable", "message": "Original clause source is unavailable"})
            processing_record = vachan_service.repository.get_processing_record(
                clause_document_id
            )
            original_text = (
                processing_record.get("full_text")
                if processing_record is not None
                else None
            )
            clause_document = next(
                (
                    item
                    for item in repository.list_documents(shipment_id)
                    if item.id == clause_document_id
                ),
                None,
            )
            if not original_text and clause_document is not None:
                try:
                    original_text = ingest_document_content(
                        clause_document,
                        content,
                        ai_provider=ai_provider,
                        max_pdf_pages=settings.ai_max_pdf_pages,
                    ).full_text
                except DocumentIngestionError as exc:
                    raise HTTPException(
                        status_code=422,
                        detail={"error": "source_unreadable", "message": str(exc)},
                    ) from exc
                except AIProviderTransientError as exc:
                    raise HTTPException(
                        status_code=503,
                        detail={"error": "ai_provider_unavailable", "message": str(exc)},
                    ) from exc
                except AIProviderError as exc:
                    raise HTTPException(
                        status_code=502,
                        detail={"error": "ai_provider_error", "message": str(exc)},
                    ) from exc
            if not original_text:
                try:
                    original_text = content.decode("utf-8-sig")
                except UnicodeDecodeError as exc:
                    raise HTTPException(status_code=422, detail={"error": "source_unreadable", "message": "Original clause source is not readable"}) from exc
            if not verify_quotation(original_text, clause_obligation.source.quoted_text):
                raise HTTPException(status_code=422, detail={"error": "source_quote_mismatch", "message": "Stored penalty clause does not match the original source"})
            try:
                amount_text, formula = calculate_penalty(
                    terms,
                    contract_value=shipment.contract_value,
                    shipment_value=shipment.contract_value,
                    shipment_currency=shipment.currency,
                    delay_days=delay_days,
                )
            except ValueError as exc:
                raise HTTPException(
                    status_code=422,
                    detail={"error": "incomplete_penalty_inputs", "message": str(exc)},
                ) from exc
            calculated_amounts.append(Decimal(amount_text))
            formula_parts.append(formula)
            source_references.append(clause_obligation.source)
            currencies.add(terms.currency)

        if len(currencies) != 1:
            raise HTTPException(
                status_code=422,
                detail={"error": "mixed_penalty_currencies", "message": "Clauses in one exposure must use the same currency."},
            )
        if len(clauses) > 1 and payload.interaction == "single":
            raise HTTPException(
                status_code=422,
                detail={"error": "penalty_interaction_required", "message": "Multiple clauses require an explicit additive, maximum, or unresolved interaction."},
            )
        try:
            combined = combine_penalties(calculated_amounts, payload.interaction)
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"error": "invalid_penalty_interaction", "message": str(exc)},
            ) from exc
        amount = (
            format(combined, "f")
            if combined is not None
            else None
        )
        exposure = FinancialExposure(
            shipment_id=shipment_id,
            obligation_id=obligation.id,
            exposure_type="confirmed_exposure" if amount is not None else "unpriced_risk",
            currency=next(iter(currencies)),
            amount=amount,
            formula=(
                f"{payload.interaction}: " + " ; ".join(formula_parts)
                if amount is not None
                else "UNPRICED_RISK: clause interaction requires human confirmation"
            ),
            source=source_references[0],
            supporting_sources=source_references,
            verification_status="reviewed_terms" if amount is not None else "needs_review",
            calculation_provenance=(
                "HUMAN_REVIEW: " + ", ".join(sorted({terms.reviewer_id for _, terms, _ in clauses}))
            ),
        )
        with repository.transaction():
            saved = repository.add_exposure(shipment_id, exposure)
            repository.add_evaluation(shipment_id, evaluate_with_exposures(shipment))
        return saved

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
    if not has_penalty_clause(clause):
        raise HTTPException(
            status_code=422,
            detail={
                "error": "not_penalty_clause",
                "message": (
                    "This confirmed obligation is not a penalty clause. "
                    "A delivery date alone cannot be priced as a financial penalty."
                ),
            },
        )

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
