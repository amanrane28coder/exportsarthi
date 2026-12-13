import json
import re
from dataclasses import dataclass
from uuid import UUID

from app.models import ExtractedFact, Obligation, SourceReference
from app.modules.vachan_amendments.schemas import (
    EvidenceSegment,
    EvidenceLocation,
    FactProposal,
    ObligationProposal,
    StructuredExtraction,
)


@dataclass(frozen=True)
class ResolvedEvidence:
    source: SourceReference
    location: EvidenceLocation


_OBLIGATION_PATTERNS = (
    (re.compile(r"\b(?:quantity|qty|minimum|maximum|at least|not less than)\b", re.I), "quantitative"),
    (re.compile(r"\b(?:partial shipment|transshipment|one lot|single shipment)\b", re.I), "logistics"),
    (re.compile(r"\b(?:certificate|inspection report|test report|documentary)\b", re.I), "documentary"),
    (re.compile(r"\b(?:penalty|penalties|liquidated damages|deduction)\b", re.I), "financial"),
    (re.compile(r"\b(?:packag|marking|pallet|carton|labelling)\w*\b", re.I), "packaging"),
    (re.compile(r"\b(?:deliver|delivery|shipment date|ship by|latest shipment)\b", re.I), "timing"),
    (re.compile(r"\b(?:comply|compliance|standard|regulation|mandatory)\b", re.I), "compliance"),
)


def _find_matches(text: str, quote: str) -> list[tuple[int, int]]:
    if not quote:
        return []
    matches: list[tuple[int, int]] = []
    cursor = 0
    while True:
        start = text.find(quote, cursor)
        if start < 0:
            break
        matches.append((start, start + len(quote)))
        cursor = start + 1
    return matches


def resolve_quotation(
    document_id: UUID,
    segments: list[EvidenceSegment],
    quoted_text: str,
    *,
    page_number: int | None = None,
    cell_reference: str | None = None,
) -> ResolvedEvidence | None:
    """Resolve a quote only when it has one exact, source-located match."""
    if not quoted_text:
        return None

    candidates = [
        segment
        for segment in segments
        if (page_number is None or segment.page_number == page_number)
        and (cell_reference is None or segment.cell_reference == cell_reference)
    ]
    hits: list[tuple[EvidenceSegment, int, int]] = []
    for segment in candidates:
        hits.extend(
            (segment, start, end)
            for start, end in _find_matches(segment.text, quoted_text)
        )
    if len(hits) != 1:
        return None

    segment, start, end = hits[0]
    return ResolvedEvidence(
        source=SourceReference(
            document_id=str(document_id),
            page_number=segment.page_number,
            start_character=start,
            end_character=end,
            quoted_text=segment.text[start:end],
        ),
        location=EvidenceLocation(
            page_number=segment.page_number,
            start_character=start,
            end_character=end,
            cell_reference=segment.cell_reference,
            location_label=segment.location_label,
        ),
    )


def verify_fact_proposals(
    document_id: UUID,
    segments: list[EvidenceSegment],
    proposals: list[FactProposal],
) -> tuple[list[ExtractedFact], list[str], dict[str, EvidenceLocation]]:
    verified: list[ExtractedFact] = []
    warnings: list[str] = []
    locations: dict[str, EvidenceLocation] = {}
    seen: set[str] = set()
    for proposal in proposals:
        source = resolve_quotation(
            document_id,
            segments,
            proposal.quoted_text,
            page_number=proposal.page_number,
            cell_reference=proposal.cell_reference,
        )
        if source is None:
            warnings.append(
                f"Rejected fact proposal '{proposal.field_name}': its quotation is absent or ambiguous in the source."
            )
            continue
        dedupe_key = json.dumps(
            [
                proposal.field_name,
                proposal.proposed_value,
                proposal.normalized_value,
                source.source.model_dump(mode="json"),
                source.location.model_dump(mode="json"),
            ],
            sort_keys=True,
            default=str,
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        verified.append(
            ExtractedFact(
                field_name=proposal.field_name,
                proposed_value=proposal.proposed_value,
                normalized_value=proposal.normalized_value,
                confidence=proposal.confidence,
                verification_status="proposed",
                source=source.source,
            )
        )
        locations[str(verified[-1].id)] = source.location
    return verified, warnings, locations


def verify_obligation_proposals(
    document_id: UUID,
    segments: list[EvidenceSegment],
    proposals: list[ObligationProposal],
) -> tuple[list[Obligation], list[str], dict[str, EvidenceLocation]]:
    verified: list[Obligation] = []
    warnings: list[str] = []
    locations: dict[str, EvidenceLocation] = {}
    seen: set[str] = set()
    for proposal in proposals:
        source = resolve_quotation(
            document_id,
            segments,
            proposal.quoted_text,
            page_number=proposal.page_number,
            cell_reference=proposal.cell_reference,
        )
        if source is None:
            warnings.append(
                f"Rejected obligation proposal '{proposal.obligation_type}': its quotation is absent or ambiguous in the source."
            )
            continue
        dedupe_key = json.dumps(
            [
                proposal.obligation_type,
                proposal.requirement,
                source.source.model_dump(mode="json"),
                source.location.model_dump(mode="json"),
            ],
            sort_keys=True,
            default=str,
        )
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)
        verified.append(
            Obligation(
                obligation_type=proposal.obligation_type,
                requirement=proposal.requirement,
                applies_if={"context": "buyer_requirement"},
                satisfied_if={"evidence": "human_or_document_verification"},
                severity=proposal.severity,
                evidence_required=proposal.evidence_required
                or ["invoice", "packing_list", "shipping_evidence"],
                source=source.source,
                confirmation_status="proposed",
                fulfilment_status="unverifiable",
            )
        )
        locations[str(verified[-1].id)] = source.location
    return verified, warnings, locations


def deterministic_obligations(
    document_id: UUID,
    segments: list[EvidenceSegment],
) -> tuple[list[Obligation], dict[str, EvidenceLocation]]:
    proposals: list[Obligation] = []
    locations: dict[str, EvidenceLocation] = {}
    for segment in segments:
        for match in re.finditer(r"(?:[^.!?\r\n]|(?<=\d)\.(?=\d))+[.!?]?", segment.text):
            quote = match.group(0).strip()
            if not quote:
                continue
            start = match.start() + len(match.group(0)) - len(match.group(0).lstrip())
            source = resolve_quotation(
                document_id,
                [segment],
                quote,
                page_number=segment.page_number,
                cell_reference=segment.cell_reference,
            )
            if source is None:
                continue
            kind = next(
                (
                    obligation_type
                    for pattern, obligation_type in _OBLIGATION_PATTERNS
                    if pattern.search(quote)
                ),
                None,
            )
            if kind is None:
                continue
            obligation = Obligation(
                    obligation_type=kind,
                    requirement=quote,
                    applies_if={"context": "buyer_requirement"},
                    satisfied_if={"evidence": "human_or_document_verification"},
                    severity="block",
                    evidence_required=["invoice", "packing_list", "shipping_evidence"],
                    source=source.source.model_copy(
                        update={
                            "start_character": start,
                            "end_character": start + len(quote),
                        }
                    ),
                    confirmation_status="proposed",
                    fulfilment_status="unverifiable",
                )
            proposals.append(obligation)
            locations[str(obligation.id)] = source.location.model_copy(
                update={
                    "start_character": start,
                    "end_character": start + len(quote),
                }
            )
    return proposals, locations


def verify_payload(
    document_id: UUID,
    segments: list[EvidenceSegment],
    payload: StructuredExtraction,
) -> tuple[list[ExtractedFact], list[Obligation], list[str], dict[str, EvidenceLocation]]:
    facts, fact_warnings, fact_locations = verify_fact_proposals(
        document_id,
        segments,
        payload.facts,
    )
    obligations, obligation_warnings, obligation_locations = verify_obligation_proposals(
        document_id,
        segments,
        payload.obligations,
    )
    return (
        facts,
        obligations,
        [*payload.warnings, *fact_warnings, *obligation_warnings],
        {**fact_locations, **obligation_locations},
    )
