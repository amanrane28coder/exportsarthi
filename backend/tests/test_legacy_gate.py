from datetime import datetime, timezone
from uuid import uuid4

from app.domain.legacy_gate import evaluate_legacy_gate
from app.domain.vachan import propose_obligations, verify_quotation
from app.models import Shipment


def shipment(**overrides):
    values = {
        "id": uuid4(),
        "buyer_name": "Test Buyer",
        "product_description": "readymade garments",
        "destination_country": "United Arab Emirates",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
        "has_iec": True,
        "has_ad_code": True,
        "has_gst_lut": True,
        "has_rcmc": True,
        "quantity": "5200",
        "quantity_unit": "pieces",
    }
    values.update(overrides)
    return Shipment(**values)


def test_missing_ad_code_blocks_clean_garment_shipment():
    result = evaluate_legacy_gate(shipment(has_ad_code=False))
    assert result.verdict == "not_ready"
    assert any(item.code == "AD_CODE_MISSING" for item in result.blockers)


def test_gst_lut_absence_with_igst_paid_is_not_a_blocker():
    result = evaluate_legacy_gate(shipment(has_gst_lut=False, igst_paid=True))
    assert not any(item.code == "GST_EXPORT_MODE_UNCONFIRMED" for item in result.blockers)


def test_clean_garment_uae_shipment_is_ready_with_fta_warning():
    result = evaluate_legacy_gate(shipment())
    assert result.verdict == "ready_to_file"


def test_unknown_quantity_prevents_ready_verdict():
    result = evaluate_legacy_gate(shipment(quantity=None))
    assert result.verdict == "needs_review"
    assert any(item.code == "QUANTITY_UNVERIFIED" for item in result.unverifiable_items)


def test_pharma_usa_has_fda_blockers():
    result = evaluate_legacy_gate(shipment(
        product_description="pharmaceutical formulation",
        destination_country="United States",
    ))
    assert result.verdict == "not_ready"
    assert any(item.code == "US_FDA_DRUG" for item in result.blockers)


def test_obligation_quotes_are_exact_and_keep_character_spans():
    source = "Buyer PO:\n  Quantity: 5,200 pieces in one lot. No partial shipment permitted."
    obligations = propose_obligations(uuid4(), source)
    assert len(obligations) == 2
    for obligation in obligations:
        assert source[obligation.source.start_character:obligation.source.end_character] == obligation.source.quoted_text
        assert obligation.confirmation_status == "proposed"
        assert obligation.fulfilment_status == "unverifiable"


def test_penalty_quote_keeps_decimal_percentage_intact():
    source = "A penalty of 0.5% per day applies for late delivery. Quantity: 5,000 pieces."
    obligations = propose_obligations(uuid4(), source)
    financial = [o for o in obligations if o.obligation_type == "financial"]
    assert len(financial) == 1
    assert financial[0].source.quoted_text == "A penalty of 0.5% per day applies for late delivery."
    assert source[financial[0].source.start_character:financial[0].source.end_character] == financial[0].source.quoted_text


def test_quote_verification_rejects_invented_text():
    assert verify_quotation("No partial shipment permitted.", "No partial shipment permitted.")
    assert not verify_quotation("No partial shipment permitted.", "Partial shipment is acceptable.")
