from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field, model_validator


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
    rule_family_id: str | None = None
    version_number: int = Field(default=1, ge=1)
    previous_version_id: str | None = None
    supersedes_rule_id: str | None = None
    rule_name: str
    jurisdiction: str
    hs_code_scope: list[str] = Field(default_factory=list)
    destination_scope: list[str] = Field(default_factory=list)
    publication_date: date | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    source_url: AnyHttpUrl
    notification_reference: str
    verified_on: date
    requirement: str
    conditions: list[str] = Field(default_factory=list)
    source_excerpt: str | None = None
    evidence_required: list[str] = Field(default_factory=list)
    severity: Literal["block", "warning", "info"] = "warning"
    source_status: Literal["unverified", "verified", "disputed", "stale"] = "verified"
    review_status: Literal["proposed", "approved", "rejected", "needs_review"] = "approved"
    reviewer_id: str | None = None
    reviewer_note: str | None = None

    @model_validator(mode="after")
    def approved_rules_require_verified_dates(self):
        if self.rule_family_id is None:
            self.rule_family_id = self.id
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("Rule expiry must be on or after its effective date")
        if self.review_status == "approved":
            if self.effective_from is None:
                raise ValueError("An approved rule must have an effective-from date")
        return self


class RegulatorySource(BaseModel):
    id: str
    authority: str
    base_url: AnyHttpUrl
    official_hosts: list[str]
    source_types: list[str] = Field(default_factory=list)


class NotificationImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1, max_length=120)
    rule_family_id: str = Field(min_length=1, max_length=120)
    rule_name: str = Field(min_length=1)
    jurisdiction: str = Field(min_length=1)
    hs_code_scope: list[str] = Field(default_factory=list)
    destination_scope: list[str] = Field(default_factory=list)
    publication_date: date
    effective_from: date | None = None
    effective_to: date | None = None
    source_url: AnyHttpUrl
    notification_reference: str = Field(min_length=1)
    verified_on: date
    requirement: str = Field(min_length=1)
    conditions: list[str] = Field(default_factory=list)
    evidence_required: list[str] = Field(default_factory=list)
    previous_version_id: str | None = None
    supersedes_rule_id: str | None = None
    source_excerpt: str = Field(min_length=1)


class RuleReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject", "needs_review"]
    reviewer_id: str = Field(min_length=1)
    reviewer_note: str | None = None
    source_verified: bool = False
    source_status: Literal["verified", "disputed", "stale"] | None = None
    effective_from: date | None = None
    effective_to: date | None = None
    conditions: list[str] | None = None


class PenaltyTier(BaseModel):
    from_delay_day: int = Field(ge=1)
    through_delay_day: int | None = Field(default=None, ge=1)
    rate_percent_per_day: Decimal = Field(gt=0)

    @model_validator(mode="after")
    def tier_bounds_are_ordered(self):
        if self.through_delay_day is not None and self.through_delay_day < self.from_delay_day:
            raise ValueError("Penalty tier end must be on or after its start")
        return self


class PenaltyTerms(BaseModel):
    model_config = ConfigDict(extra="forbid")

    penalty_type: Literal[
        "daily_percentage",
        "fixed",
        "tiered_daily_percentage",
        "quantity_shortfall",
        "documentary",
    ]
    currency: str = Field(min_length=3, max_length=3)
    base: Literal["contract_value", "shipment_value"] | None = None
    rate_percent_per_day: Decimal | None = Field(default=None, gt=0)
    fixed_amount: Decimal | None = Field(default=None, ge=0)
    amount_per_unit: Decimal | None = Field(default=None, ge=0)
    shortfall_quantity: Decimal | None = Field(default=None, ge=0)
    grace_period_days: int = Field(default=0, ge=0)
    cap_amount: Decimal | None = Field(default=None, ge=0)
    cap_percent_of_base: Decimal | None = Field(default=None, ge=0)
    tiers: list[PenaltyTier] = Field(default_factory=list)
    reviewer_id: str = Field(min_length=1)
    reviewer_note: str | None = None

    @model_validator(mode="after")
    def terms_match_penalty_type(self):
        if self.cap_percent_of_base is not None and self.penalty_type not in {
            "daily_percentage",
            "tiered_daily_percentage",
        }:
            raise ValueError("A percentage-of-base cap requires a percentage penalty with a selected base")
        if self.penalty_type == "daily_percentage":
            if self.rate_percent_per_day is None or self.base is None:
                raise ValueError("Daily percentage penalties require a rate and value base")
        elif self.penalty_type in {"fixed", "documentary"}:
            if self.fixed_amount is None:
                raise ValueError("Fixed and documentary penalties require an explicit amount")
        elif self.penalty_type == "tiered_daily_percentage":
            if self.base is None or not self.tiers:
                raise ValueError("Tiered penalties require a value base and at least one tier")
            ordered = sorted(self.tiers, key=lambda tier: tier.from_delay_day)
            for previous, current in zip(ordered, ordered[1:]):
                if previous.through_delay_day is None or current.from_delay_day <= previous.through_delay_day:
                    raise ValueError("Penalty tiers must be non-overlapping and bounded")
        elif self.penalty_type == "quantity_shortfall":
            if self.amount_per_unit is None or self.shortfall_quantity is None:
                raise ValueError("Quantity shortfall penalties require quantity and amount per unit")
        return self


class PenaltyClauseInput(BaseModel):
    obligation_id: UUID
    terms: PenaltyTerms
    delay_days: int | None = Field(default=None, ge=0)


class RuleReplayInput(BaseModel):
    event_date_from: date
    event_date_to: date
    event_type: str | None = None

    @model_validator(mode="after")
    def replay_dates_are_ordered(self):
        if self.event_date_from > self.event_date_to:
            raise ValueError("Replay start date must be on or before end date")
        return self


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
    terms: PenaltyTerms | None = None
    interaction: Literal["single", "additive", "maximum", "unresolved"] = "single"
    additional_clauses: list[PenaltyClauseInput] = Field(default_factory=list)


class FinancialExposure(BaseModel):
    id: UUID = Field(default_factory=uuid4)
    shipment_id: UUID
    obligation_id: UUID | None = None
    exposure_type: Literal[
        "confirmed_exposure",
        "unpriced_risk",
        "unverified_incentive",
        "verified_incentive",
        "not_eligible",
    ]
    currency: str | None = None
    amount: str | None = None
    formula: str
    source: SourceReference | None = None
    supporting_sources: list[SourceReference] = Field(default_factory=list)
    source_url: AnyHttpUrl | None = None
    notification_reference: str | None = None
    schedule_id: str | None = None
    source_verified_on: date | None = None
    status_reason: str | None = None
    verification_status: str
    calculation_provenance: str | None = None


class IncentiveSchedule(BaseModel):
    id: str
    scheme: Literal[
        "RoDTEP",
        "Duty Drawback",
        "RoSCTL",
        "Advance Authorisation",
        "FTA",
    ]
    hs_code_scope: list[str] = Field(default_factory=list)
    destination_scope: list[str] = Field(default_factory=list)
    eligible_export_types: list[Literal["DTA", "AA", "SEZ", "EOU"]] = Field(default_factory=lambda: ["DTA"])
    effective_from: date
    effective_to: date | None = None
    publication_date: date
    notification_reference: str
    source_url: AnyHttpUrl
    supporting_source_urls: list[AnyHttpUrl] = Field(default_factory=list)
    source_excerpt: str = Field(min_length=1)
    unit: str
    currency: str = "INR"
    rate_percent: Decimal | None = Field(default=None, ge=0)
    cap_per_unit: Decimal | None = Field(default=None, ge=0)
    exclusions: list[str] = Field(default_factory=list)
    excluded_schemes: list[str] = Field(default_factory=list)
    stackable_with: list[str] = Field(default_factory=list)
    verified_on: date
    source_status: Literal["unverified", "verified", "disputed", "stale"] = "unverified"
    review_status: Literal["proposed", "approved", "rejected", "needs_review"] = "proposed"
    reviewer_id: str | None = None
    reviewer_note: str | None = None

    @model_validator(mode="after")
    def schedule_has_a_calculation_basis(self):
        if self.effective_to and self.effective_to < self.effective_from:
            raise ValueError("Schedule expiry must be on or after its effective date")
        if self.rate_percent is None and self.cap_per_unit is None:
            raise ValueError("A schedule requires a verified percentage or per-unit cap")
        if self.review_status == "approved" and self.source_status != "verified":
            raise ValueError("An approved schedule must have a verified primary source")
        return self


class IncentiveScheduleReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject", "needs_review"]
    reviewer_id: str = Field(min_length=1)
    reviewer_note: str | None = None
    source_verified: bool = False
    source_status: Literal["verified", "disputed", "stale"] | None = None


class IncentiveCalculationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheme: Literal[
        "RoDTEP",
        "Duty Drawback",
        "RoSCTL",
        "Advance Authorisation",
        "FTA",
    ]
    event_date: date
    export_type: Literal["DTA", "AA", "SEZ", "EOU"]
    fob_value_inr: Decimal = Field(gt=0)
    quantity_kg: Decimal = Field(gt=0)
    other_schemes: list[str] = Field(default_factory=list)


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
