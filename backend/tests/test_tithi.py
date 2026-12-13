from datetime import date, datetime, timezone
from uuid import uuid4

from app.domain.tithi import replay_rules, rule_status_for_shipment, tithi_findings
from app.models import Shipment, StatutoryRule


def shipment(**overrides):
    values = {
        "id": uuid4(),
        "buyer_name": "Tithi test buyer",
        "product_description": "synthetic fixture",
        "hs_code": "610910",
        "destination_country": "UAE",
        "quantity": "10",
        "quantity_unit": "pieces",
        "has_iec": True,
        "has_ad_code": True,
        "has_gst_lut": True,
        "has_rcmc": True,
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    values.update(overrides)
    return Shipment(**values)


def synthetic_rule(**overrides):
    values = {
        "id": "synthetic-test-rule",
        "rule_name": "Synthetic effective-dated test fixture",
        "jurisdiction": "TEST",
        "hs_code_scope": ["6109"],
        "destination_scope": ["UAE"],
        "effective_from": date(2026, 1, 1),
        "effective_to": date(2026, 12, 31),
        "source_url": "https://example.invalid/synthetic-rule",
        "notification_reference": "SYNTHETIC-TEST-ONLY",
        "verified_on": date(2026, 1, 1),
        "requirement": "Test-only evidence requirement",
        "evidence_required": ["test_document"],
        "source_status": "verified",
    }
    values.update(overrides)
    return StatutoryRule(**values)


def test_effective_date_replay_reports_newly_applicable_rule():
    current_shipment = shipment()
    rule = synthetic_rule()
    replay = replay_rules(
        [rule],
        current_shipment,
        date(2025, 12, 31),
        date(2026, 1, 1),
    )
    assert replay["changes"][0]["change"] == "newly_applicable"
    assert replay["changes"][0]["status_before"] == "not_applicable"
    assert replay["changes"][0]["status_after"] == "applicable"


def test_hs_and_destination_scope_are_checked():
    rule = synthetic_rule()
    assert rule_status_for_shipment(rule, shipment(hs_code="6201"), date(2026, 2, 1)) == "not_applicable"
    assert rule_status_for_shipment(rule, shipment(destination_country="Canada"), date(2026, 2, 1)) == "not_applicable"
    assert rule_status_for_shipment(rule, shipment(hs_code=None), date(2026, 2, 1)) == "unverifiable"


def test_disputed_rule_is_unverifiable_not_applicable_or_green():
    rule = synthetic_rule(source_status="disputed")
    findings, applicable = tithi_findings([rule], shipment(), date(2026, 2, 1))
    assert applicable[0]["status"] == "unverifiable"
    assert findings[0].code == "TITHI_RULE_UNVERIFIABLE"


def test_expired_rule_is_reported_in_replay():
    rule = synthetic_rule()
    replay = replay_rules([rule], shipment(), date(2026, 12, 31), date(2027, 1, 1))
    assert replay["changes"][0]["change"] == "expired"


def test_empty_catalogue_is_not_reported_as_no_rule_changes():
    current_shipment = shipment()
    findings, applicable = tithi_findings([], current_shipment, date(2026, 2, 1))
    replay = replay_rules([], current_shipment, date(2026, 1, 1), date(2026, 2, 1))

    assert findings[0].code == "TITHI_CATALOGUE_UNAVAILABLE"
    assert applicable == []
    assert replay["catalogue_status"] == "unavailable"
    assert replay["changes"] == []
