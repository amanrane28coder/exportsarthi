from datetime import datetime, timezone
from uuid import uuid4

from app.models import ExtractedFact, Obligation, SourceReference
from app.modules.vachan_amendments.amendment_engine import build_amendment_candidate
from app.modules.vachan_amendments.evidence import resolve_quotation, verify_payload
from app.modules.vachan_amendments.schemas import (
    EvidenceSegment,
    FactProposal,
    ObligationProposal,
    StructuredExtraction,
)


def test_missing_and_repeated_quotes_are_rejected():
    document_id = uuid4()
    segments = [EvidenceSegment(text="Buyer requires 500 cartons. Buyer requires 500 cartons.")]

    assert resolve_quotation(document_id, segments, "Not present") is None
    assert resolve_quotation(document_id, segments, "500 cartons") is None


def test_page_or_cell_location_disambiguates_repeated_source_text():
    document_id = uuid4()
    segments = [
        EvidenceSegment(text="500 cartons", page_number=1, cell_reference="A1"),
        EvidenceSegment(text="500 cartons", page_number=2, cell_reference="A2"),
    ]

    source = resolve_quotation(
        document_id,
        segments,
        "500 cartons",
        page_number=2,
        cell_reference="A2",
    )
    assert source is not None
    assert source.source.page_number == 2
    assert source.location.cell_reference == "A2"
    assert source.source.start_character == 0


def test_untrusted_structured_output_requires_exact_source_quotes():
    document_id = uuid4()
    segments = [EvidenceSegment(text="Incoterm: FOB Nhava Sheva.", page_number=1)]
    payload = StructuredExtraction(
        facts=[
            FactProposal(
                field_name="incoterm",
                proposed_value="FOB",
                quoted_text="Incoterm: FOB Nhava Sheva.",
                page_number=1,
            ),
            FactProposal(
                field_name="currency",
                proposed_value="USD",
                quoted_text="Currency: USD",
                page_number=1,
            ),
        ],
        obligations=[
            ObligationProposal(
                obligation_type="logistics",
                requirement="Use FOB Nhava Sheva.",
                quoted_text="FOB Nhava Sheva",
                page_number=1,
            )
        ],
    )

    facts, obligations, warnings, locations = verify_payload(document_id, segments, payload)

    assert len(facts) == 1
    assert facts[0].verification_status == "proposed"
    assert facts[0].source.quoted_text == "Incoterm: FOB Nhava Sheva."
    assert len(obligations) == 1
    assert obligations[0].confirmation_status == "proposed"
    assert len(warnings) == 1
    assert locations[str(facts[0].id)].page_number == 1


def _fact(document_id, value, quote, field="quantity"):
    return ExtractedFact(
        field_name=field,
        proposed_value=value,
        normalized_value=value,
        confidence=0.9,
        verification_status="proposed",
        source=SourceReference(
            document_id=str(document_id),
            quoted_text=quote,
            start_character=0,
            end_character=len(quote),
        ),
    )


def test_field_level_amendment_is_a_candidate_and_never_auto_confirms():
    previous_id = uuid4()
    current_id = uuid4()
    old_fact = _fact(previous_id, "500 cartons", "Quantity: 500 cartons")
    new_fact = _fact(current_id, "600 cartons", "Quantity: 600 cartons")
    old_obligation = Obligation(
        obligation_type="quantitative",
        requirement="Quantity: 500 cartons",
        severity="block",
        source=old_fact.source,
    )

    amendment, conflicts = build_amendment_candidate(
        shipment_id=uuid4(),
        previous_document_id=previous_id,
        current_document_id=current_id,
        received_at=datetime.now(timezone.utc),
        previous_facts=[old_fact],
        current_facts=[new_fact],
        previous_obligations=[old_obligation],
        relationship_explicit=True,
    )

    assert amendment is not None
    assert amendment.changed_fields[0]["old_value"] == "500 cartons"
    assert amendment.changed_fields[0]["new_value"] == "600 cartons"
    assert amendment.candidate_supersession == old_obligation.id
    assert amendment.confirmed_supersession is None
    assert amendment.resolution_status == "proposed"
    assert conflicts == []


def test_inferred_predecessor_and_conflicting_fields_require_review():
    previous_id = uuid4()
    current_id = uuid4()
    old_facts = [
        _fact(previous_id, "500 cartons", "Quantity: 500 cartons"),
        _fact(previous_id, "700 cartons", "Quantity: 700 cartons"),
    ]
    amendment, conflicts = build_amendment_candidate(
        shipment_id=uuid4(),
        previous_document_id=previous_id,
        current_document_id=current_id,
        received_at=datetime.now(timezone.utc),
        previous_facts=old_facts,
        current_facts=[_fact(current_id, "600 cartons", "Quantity: 600 cartons")],
        previous_obligations=[],
        relationship_explicit=False,
    )

    assert amendment is not None
    assert amendment.resolution_status == "needs_review"
    assert amendment.candidate_supersession is None
    assert any("conflicting values" in message for message in conflicts)
    assert any("inferred" in message for message in conflicts)
