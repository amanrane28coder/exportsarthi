from dataclasses import dataclass
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field


class AIProviderError(RuntimeError):
    """Base error raised by document AI providers."""


class AIProviderConfigurationError(AIProviderError):
    """Raised when an AI provider is misconfigured or unsupported."""


class AIProviderTransientError(AIProviderError):
    """Raised on timeouts, rate limits, or upstream server errors."""


class AIProviderResponseError(AIProviderError):
    """Raised when the provider returns an invalid or rejected response."""


@dataclass(frozen=True)
class ExtractedSegment:
    """Single extracted text block with deterministic location metadata."""

    text: str
    page_number: int | None = None
    location_label: str | None = None
    scanned: bool = False
    cell_spans: dict[str, tuple[int, int]] | None = None


class StructuredFactProposal(BaseModel):
    """Schema-constrained shipment fact proposed by an AI provider."""

    model_config = ConfigDict(extra="ignore")

    field_name: str = Field(min_length=1)
    proposed_value: Any
    normalized_value: Any = None
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    quoted_text: str = Field(min_length=1)
    page_number: int | None = Field(default=None, ge=1)
    cell_reference: str | None = None


class StructuredObligationProposal(BaseModel):
    """Schema-constrained Vachan obligation proposed by an AI provider."""

    model_config = ConfigDict(extra="ignore")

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
    amendment_summary: str | None = None


class StructuredExtractionPayload(BaseModel):
    """Strict JSON payload returned by an AI extraction model."""

    model_config = ConfigDict(extra="ignore")

    facts: list[StructuredFactProposal] = Field(default_factory=list)
    obligations: list[StructuredObligationProposal] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class DocumentAIProvider(Protocol):
    """Replaceable AI backend interface for OCR parsing and structured extraction."""

    def parse_page_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        *,
        page_number: int = 1,
    ) -> str: ...

    def extract_document(
        self,
        *,
        filename: str,
        document_type: str,
        segments: list[ExtractedSegment],
    ) -> StructuredExtractionPayload: ...
