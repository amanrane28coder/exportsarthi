import re
from uuid import UUID

from app.models import Obligation, SourceReference


def verify_quotation(original_text: str, quoted_text: str) -> bool:
    return bool(quoted_text) and quoted_text in original_text


def propose_obligations(document_id: UUID, original_text: str) -> list[Obligation]:
    obligations: list[Obligation] = []
    patterns = [
        ("quantity", r"([^.]*quantity[^.]*\.)", "quantitative"),
        ("no_partial", r"([^.]*no partial shipment[^.]*\.)", "logistics"),
        ("one_lot", r"([^.]*one lot[^.]*\.)", "logistics"),
        ("certificate", r"([^.]*(certificate|certificate required)[^.]*\.)", "documentary"),
        ("packaging", r"([^.]*(packag|marking|pallet)[^.]*\.)", "packaging"),
    ]
    for field_name, pattern, obligation_type in patterns:
        match = re.search(pattern, original_text, re.IGNORECASE)
        if not match:
            continue
        quotation = match.group(1).strip()
        if not verify_quotation(original_text, quotation):
            continue
        source = SourceReference(
            document_id=str(document_id),
            start_character=original_text.find(quotation),
            end_character=original_text.find(quotation) + len(quotation),
            quoted_text=quotation,
        )
        obligations.append(Obligation(
            obligation_type=obligation_type,
            requirement=quotation,
            applies_if={"context": "buyer_requirement"},
            satisfied_if={"evidence": "human_or_document_verification"},
            severity="block",
            evidence_required=["invoice", "packing_list", "shipping_evidence"],
            source=source,
            confirmation_status="proposed",
            fulfilment_status="unverifiable",
        ))
    return obligations
