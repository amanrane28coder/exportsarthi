from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.models import Amendment, Document, ExtractedFact, Obligation


DocumentType = Literal[
    "purchase_order",
    "buyer_email",
    "specification",
    "invoice",
    "packing_list",
    "supplier_invoice",
    "certificate",
    "shipping_instruction",
    "other",
]


class EvidenceSegment(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    page_number: int | None = Field(default=None, ge=1)
    cell_reference: str | None = None
    location_label: str | None = None
    scanned: bool = False


class EmailMetadata(BaseModel):
    sender: str | None = None
    received_at: datetime | None = None
    message_id: str | None = None
    subject: str | None = None
    attachment_names: list[str] = Field(default_factory=list)


class DocumentParseResult(BaseModel):
    segments: list[EvidenceSegment] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    unsupported: bool = False
    email: EmailMetadata | None = None

    @property
    def full_text(self) -> str:
        return "\n\n".join(segment.text for segment in self.segments if segment.text.strip())


class FactProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field_name: Literal[
        "buyer_name",
        "buyer_address",
        "seller_name",
        "seller_address",
        "product_description",
        "hs_code_candidate",
        "quantity",
        "quantity_unit",
        "contract_value",
        "currency",
        "unit_price",
        "destination_country",
        "port_of_discharge",
        "port_of_loading",
        "incoterm",
        "latest_shipment_date",
        "expected_delivery_date",
        "payment_terms",
        "packing_condition",
        "marking_condition",
        "shipment_condition",
        "required_certificate",
        "required_inspection",
        "buyer_penalty",
        "amendment_instruction",
    ]
    proposed_value: Any
    normalized_value: Any = None
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    quoted_text: str = Field(min_length=1)
    page_number: int | None = Field(default=None, ge=1)
    cell_reference: str | None = None


class ObligationProposal(BaseModel):
    model_config = ConfigDict(extra="forbid")

    obligation_type: Literal[
        "quantitative",
        "logistics",
        "documentary",
        "financial",
        "packaging",
        "timing",
        "compliance",
        "amendment",
        "other",
    ] = "other"
    requirement: str = Field(min_length=1)
    severity: Literal["block", "warning", "info"] = "block"
    evidence_required: list[str] = Field(default_factory=list)
    quoted_text: str = Field(min_length=1)
    page_number: int | None = Field(default=None, ge=1)
    cell_reference: str | None = None
    is_amendment: bool = False


class StructuredExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    facts: list[FactProposal] = Field(default_factory=list)
    obligations: list[ObligationProposal] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EvidenceLocation(BaseModel):
    page_number: int | None = Field(default=None, ge=1)
    start_character: int | None = Field(default=None, ge=0)
    end_character: int | None = Field(default=None, ge=0)
    cell_reference: str | None = None
    location_label: str | None = None


class UploadResponse(BaseModel):
    document: Document
    sha256: str = Field(min_length=64, max_length=64)
    duplicate: bool = False
    predecessor_document_id: UUID | None = None
    relationship_status: Literal["explicit", "inferred", "unlinked"] = "unlinked"


class ExtractionResponse(BaseModel):
    document_id: UUID
    status: Literal["extracted", "needs_review", "unsupported_format"]
    facts: list[ExtractedFact] = Field(default_factory=list)
    candidate_obligations: list[Obligation] = Field(default_factory=list)
    evidence_locations: dict[str, EvidenceLocation] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    attempt_count: int = Field(default=0, ge=0)
    amendment: Amendment | None = None


class ObligationDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["confirm", "reject"]
    reviewer_note: str | None = Field(default=None, max_length=2000)


class AmendmentDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["confirm_supersession", "reject_supersession", "needs_review"]
    reviewer_note: str | None = Field(default=None, max_length=2000)


class VersionMetadataInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sender: str | None = Field(default=None, max_length=320)
    received_at: datetime | None = None
    predecessor_document_id: UUID | None = None
    attachment_of_document_id: UUID | None = None


class DocumentVersion(BaseModel):
    document_id: UUID
    shipment_id: UUID
    document_type: str
    predecessor_document_id: UUID | None = None
    attachment_of_document_id: UUID | None = None
    attachment_names: list[str] = Field(default_factory=list)
    sender: str | None = None
    received_at: datetime
    received_at_source: Literal["user_input", "email_header", "upload_time"]
    message_id: str | None = None
    subject: str | None = None
    relationship_status: Literal["explicit", "inferred", "unlinked"]
    created_at: datetime


class AmendmentDecisionRecord(BaseModel):
    id: UUID
    amendment_id: UUID
    shipment_id: UUID
    decision: Literal["confirm_supersession", "reject_supersession", "needs_review"]
    reviewer_note: str | None = None
    actor: str
    decided_at: datetime


class AmendmentHistoryResponse(BaseModel):
    versions: list[DocumentVersion] = Field(default_factory=list)
    amendments: list[Amendment] = Field(default_factory=list)
    decisions: list[AmendmentDecisionRecord] = Field(default_factory=list)


class AmendmentResolutionResponse(BaseModel):
    amendment: Amendment
    affected_obligation_ids: list[UUID] = Field(default_factory=list)
    reevaluation_required: bool


class ProcessingStatusResponse(BaseModel):
    document_id: UUID
    status: str
    attempt_count: int
    error: str | None = None


class DocumentStatusItem(BaseModel):
    document: Document
    status: str
    attempt_count: int
    error: str | None = None
