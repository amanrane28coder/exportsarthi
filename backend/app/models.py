from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class ShipmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    shipment_reference: str | None = None
    buyer_name: str
    seller_name: str | None = None
    product_description: str
    hs_code: str | None = None
    destination_country: str
    port_of_loading: str | None = None
    incoterm: str | None = None
    currency: str | None = None
    quantity: str | None = None
    quantity_unit: str | None = None
    contract_value: str | None = None
    expected_delivery_date: date | None = None
    latest_shipment_date: date | None = None
    payment_terms: str | None = None

    has_iec: bool | None = None
    has_ad_code: bool | None = None
    has_gst_lut: bool | None = None
    igst_paid: bool | None = None
    has_rcmc: bool | None = None
    msme: bool | None = None
    imported_inputs: bool | None = None
    transport_mode: str | None = None


class ShipmentPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    buyer_name: str | None = None
    seller_name: str | None = None
    product_description: str | None = None
    hs_code: str | None = None
    destination_country: str | None = None
    port_of_loading: str | None = None
    incoterm: str | None = None
    currency: str | None = None
    quantity: str | None = None
    quantity_unit: str | None = None
    contract_value: str | None = None
    expected_delivery_date: date | None = None
    latest_shipment_date: date | None = None
    payment_terms: str | None = None
    has_iec: bool | None = None
    has_ad_code: bool | None = None
    has_gst_lut: bool | None = None
    igst_paid: bool | None = None
    has_rcmc: bool | None = None
    msme: bool | None = None
    imported_inputs: bool | None = None
    transport_mode: str | None = None


class Shipment(ShipmentCreate):
    id: UUID
    created_at: datetime
    updated_at: datetime


class SourceReference(BaseModel):
    document_id: str
    page_number: int | None = Field(default=None, ge=1)
    start_character: int | None = Field(default=None, ge=0)
    end_character: int | None = Field(default=None, ge=0)
    quoted_text: str
    normalized_bbox: list[float] | None = None
    cell_reference: str | None = None
    location_label: str | None = None


class FulfilmentReview(BaseModel):
    status: Literal["satisfied", "unsatisfied"]
    evidence: SourceReference
    reviewed_at: datetime
    reviewer_note: str | None = None


class Document(BaseModel):
    id: UUID
    document_type: str
    filename: str
    mime_type: str | None = None
    processing_status: str
    uploaded_at: datetime
    source_reference_count: int = 0


class ExtractedFact(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    field_name: str
    proposed_value: Any = None
    normalized_value: Any = None
    confidence: float = Field(ge=0, le=1)
    verification_status: str
    source: SourceReference


class AuditEvent(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    shipment_id: UUID | None = None
    event_type: str
    previous_value: Any = None
    new_value: Any = None
    actor: str = "service"
    timestamp: datetime


class Obligation(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    obligation_type: str
    requirement: str
    applies_if: dict[str, Any] = Field(default_factory=dict)
    satisfied_if: dict[str, Any] = Field(default_factory=dict)
    severity: str
    effective_from: date | None = None
    effective_to: date | None = None
    supersedes_id: UUID | None = None
    evidence_required: list[str] = Field(default_factory=list)
    source: SourceReference
    confirmation_status: str = "proposed"
    fulfilment_status: str = "unverifiable"
    fulfilment_evidence: SourceReference | None = None
    fulfilment_reviewed_at: datetime | None = None
    fulfilment_reviewer_note: str | None = None
    fulfilment_reviews: list[FulfilmentReview] = Field(default_factory=list)


class Amendment(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    source_document_id: UUID
    received_at: datetime
    changed_fields: list[dict[str, Any]] = Field(default_factory=list)
    candidate_supersession: UUID | None = None
    confirmed_supersession: UUID | None = None
    resolution_status: Literal["proposed", "confirmed", "rejected", "needs_review"] = "proposed"


class AmendmentDecision(BaseModel):
    decision: Literal["confirm_supersession", "reject_supersession", "needs_review"]
    reviewer_note: str | None = None


class FeasibilityTask(BaseModel):
    id: str
    name: str
    duration_days: int | None = Field(default=None, ge=0)
    provenance: Literal["VERIFIED", "TYPICAL", "USER_INPUT", "UNVERIFIABLE"]
    depends_on: list[str] = Field(default_factory=list)


class FeasibilityPlanInput(BaseModel):
    planning_date: date
    deadline: date
    tasks: list[FeasibilityTask] = Field(min_length=1)


class StatutoryRule(BaseModel):
    id: str
    rule_name: str
    jurisdiction: str
    hs_code_scope: list[str] = Field(default_factory=list)
    destination_scope: list[str] = Field(default_factory=list)
    effective_from: date
    effective_to: date | None = None
    source_url: AnyHttpUrl
    notification_reference: str
    verified_on: date
    requirement: str
    evidence_required: list[str] = Field(default_factory=list)
    severity: Literal["block", "warning", "info"] = "warning"
    source_status: Literal["verified", "disputed", "stale"] = "verified"


class RuleReplayInput(BaseModel):
    event_date_from: date
    event_date_to: date
    event_type: str | None = None


class EvaluationRequest(BaseModel):
    evaluation_date: date | None = None
    event_type: str | None = None
    reason: str | None = None


class FulfilmentReviewRequest(BaseModel):
    status: Literal["satisfied", "unsatisfied"]
    evidence_document_id: UUID
    quoted_text: str = Field(min_length=1)
    start_character: int | None = Field(default=None, ge=0)
    end_character: int | None = Field(default=None, ge=0)
    reviewer_note: str | None = None


class PenaltyExposureRequest(BaseModel):
    obligation_id: UUID
    delay_days: int | None = Field(default=None, ge=0)


class FinancialExposure(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    shipment_id: UUID
    obligation_id: UUID | None = None
    exposure_type: Literal[
        "confirmed_exposure",
        "unpriced_risk",
        "unverified_incentive",
        "verified_incentive",
    ]
    currency: str | None = None
    amount: str | None = None
    formula: str
    source: SourceReference
    verification_status: str
    calculation_provenance: str | None = None


class Finding(BaseModel):
    code: str
    message: str
    severity: str
    basis: str


class Evaluation(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    shipment_id: UUID
    evaluated_at: datetime
    evaluation_date: date | None = None
    event_type: str | None = None
    ruleset_version: str
    verdict: str
    blockers: list[Finding] = Field(default_factory=list)
    warnings: list[Finding] = Field(default_factory=list)
    unverifiable_items: list[Finding] = Field(default_factory=list)
    exposure_summary: dict[str, Any] = Field(default_factory=dict)
    recommended_actions: list[Finding] = Field(default_factory=list)
