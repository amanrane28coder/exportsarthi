import re
from uuid import UUID

from app.models import Obligation, SourceReference


def verify_quotation(original_text: str, quoted_text: str) -> bool:
    return bool(quoted_text) and quoted_text in original_text


def propose_obligations(document_id: UUID, original_text: str) -> list[Obligation]:
    obligations: list[Obligation] = []
    patterns = [
        (re.compile(r"\b(?:quantity|qty)\b", re.IGNORECASE), "quantitative"),
        (re.compile(r"\b(?:no partial|partial shipment not permitted|one lot)\b", re.IGNORECASE), "logistics"),
        (re.compile(r"\b(?:certificate|certificate of origin|inspection report)\b", re.IGNORECASE), "documentary"),
        (re.compile(r"\b(?:penalt(?:y|ies)|liquidated damages)\b", re.IGNORECASE), "financial"),
        (re.compile(r"\b(?:packag|marking|pallet)\w*\b", re.IGNORECASE), "packaging"),
        (re.compile(r"\b(?:deliver|delivery|latest shipment|ship by)\b", re.IGNORECASE), "timing"),
    ]

    for match in re.finditer(r"[^.!?\r\n]+[.!?]?", original_text):
        quotation = match.group(0).strip()
        if not quotation:
            continue
        start = match.start() + len(match.group(0)) - len(match.group(0).lstrip())
        end = start + len(quotation)
        if not verify_quotation(original_text[start:end], quotation):
            continue
        obligation_type = next((kind for pattern, kind in patterns if pattern.search(quotation)), None)
        if obligation_type is None:
            continue
        source = SourceReference(
            document_id=str(document_id),
            start_character=start,
            end_character=end,
            quoted_text=quotation,
        )
        obligations.append(
            Obligation(
                obligation_type=obligation_type,
                requirement=quotation,
                applies_if={"context": "buyer_requirement"},
                satisfied_if={"evidence": "human_or_document_verification"},
                severity="block",
                evidence_required=["invoice", "packing_list", "shipping_evidence"],
                source=source,
                confirmation_status="proposed",
                fulfilment_status="unverifiable",
            )
        )
    return obligations
