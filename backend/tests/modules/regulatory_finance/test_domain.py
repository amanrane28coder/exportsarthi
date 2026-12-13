from datetime import date, datetime, timezone
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domain.tithi import replay_rules, rule_status_for_shipment
from app.models import IncentiveSchedule, PenaltyTerms, Shipment, StatutoryRule
from app.modules.regulatory_finance.catalog import initial_incentive_schedules
from app.modules.regulatory_finance.incentives import calculate_incentive
from app.modules.regulatory_finance.penalties import calculate_penalty, combine_penalties


def sample_shipment(**overrides):
    values = {
        "id": uuid4(),
        "buyer_name": "Finance fixture",
        "product_description": "Accelerated freeze dried product",
        "hs_code": "03061610",
        "destination_country": "UAE",
        "currency": "USD",
        "contract_value": "1000",
        "created_at": datetime.now(timezone.utc),
        "updated_at": datetime.now(timezone.utc),
    }
    values.update(overrides)
    return Shipment(**values)


def test_daily_penalty_grace_period_and_cap_use_decimal_arithmetic():
    terms = PenaltyTerms(
        penalty_type="daily_percentage",
        currency="USD",
        base="contract_value",
        rate_percent_per_day="50",
        grace_period_days=1,
        cap_amount="1000",
        reviewer_id="reviewer-1",
    )
    amount, formula = calculate_penalty(
        terms,
        contract_value="1000.25",
        shipment_value=None,
        shipment_currency="USD",
        delay_days=5,
    )
    assert amount == "1000.00"
    assert "4 billable day(s)" in formula


def test_percentage_cap_and_currency_are_applied_to_every_penalty_type():
    capped = PenaltyTerms(
        penalty_type="daily_percentage",
        currency="USD",
        base="contract_value",
        rate_percent_per_day="50",
        cap_percent_of_base="10",
        reviewer_id="reviewer-1",
    )
    amount, formula = calculate_penalty(
        capped,
        contract_value="1000",
        shipment_value=None,
        shipment_currency="USD",
        delay_days=5,
    )
    assert amount == "100.00"
    assert "capped at 10% of 1000 USD (100)" in formula

    fixed_eur = PenaltyTerms(
        penalty_type="fixed",
        currency="EUR",
        fixed_amount="25",
        reviewer_id="reviewer-1",
    )
    with pytest.raises(ValueError, match="must match shipment currency"):
        calculate_penalty(
            fixed_eur,
            contract_value="1000",
            shipment_value=None,
            shipment_currency="USD",
            delay_days=None,
        )


def test_tiered_penalty_and_shortfall_preserve_fractions():
    tiered = PenaltyTerms(
        penalty_type="tiered_daily_percentage",
        currency="USD",
        base="contract_value",
        tiers=[
            {"from_delay_day": 1, "through_delay_day": 2, "rate_percent_per_day": "1"},
            {"from_delay_day": 3, "rate_percent_per_day": "2"},
        ],
        reviewer_id="reviewer-1",
    )
    amount, _ = calculate_penalty(
        tiered,
        contract_value="10000.25",
        shipment_value=None,
        shipment_currency="USD",
        delay_days=3,
    )
    assert amount == "400.010"

    shortfall = PenaltyTerms(
        penalty_type="quantity_shortfall",
        currency="EUR",
        amount_per_unit="0.375",
        shortfall_quantity="2.5",
        reviewer_id="reviewer-1",
    )
    shortfall_amount, _ = calculate_penalty(
        shortfall,
        contract_value=None,
        shipment_value=None,
        shipment_currency=None,
        delay_days=None,
    )
    assert shortfall_amount == "0.9375"
    assert combine_penalties([Decimal("10.50"), Decimal("12")], "maximum") == Decimal("12")
    assert combine_penalties([Decimal("10.50"), Decimal("12")], "unresolved") is None


def test_penalty_terms_reject_missing_terms_and_uncovered_tier_days():
    with pytest.raises(ValidationError):
        PenaltyTerms(
            penalty_type="daily_percentage",
            currency="USD",
            reviewer_id="reviewer-1",
        )
    terms = PenaltyTerms(
        penalty_type="tiered_daily_percentage",
        currency="USD",
        base="contract_value",
        tiers=[{"from_delay_day": 1, "through_delay_day": 2, "rate_percent_per_day": "1"}],
        reviewer_id="reviewer-1",
    )
    with pytest.raises(ValueError, match="do not cover"):
        calculate_penalty(
            terms,
            contract_value="100",
            shipment_value=None,
            shipment_currency="USD",
            delay_days=3,
        )
    with pytest.raises(ValueError, match="currency must match"):
        calculate_penalty(
            PenaltyTerms(
                penalty_type="daily_percentage",
                currency="EUR",
                base="contract_value",
                rate_percent_per_day="1",
                reviewer_id="reviewer-1",
            ),
            contract_value="100",
            shipment_value=None,
            shipment_currency="USD",
            delay_days=1,
        )


def test_verified_rodtep_schedule_applies_rate_and_unit_cap_without_fx_or_stacking():
    shipment = sample_shipment()
    proposal = initial_incentive_schedules()[0]
    request = {
        "scheme": "RoDTEP",
        "event_date": date(2026, 12, 1),
        "export_type": "DTA",
        "fob_value_inr": Decimal("100000"),
        "quantity_kg": Decimal("10"),
        "other_schemes": [],
    }
    unreviewed = calculate_incentive([proposal], shipment, **request)
    assert unreviewed["status"] == "unverified_incentive"
    assert unreviewed["amount"] is None

    approved = proposal.model_copy(update={"review_status": "approved", "reviewer_id": "reviewer-1"})
    priced = calculate_incentive([approved], shipment, **request)
    assert priced["status"] == "verified_incentive"
    assert priced["amount"] == "690.00"
    assert priced["currency"] == "INR"
    assert "min(" in priced["formula"]

    stacked = calculate_incentive(
        [approved],
        shipment,
        **{**request, "other_schemes": ["RoSCTL"]},
    )
    assert stacked["status"] == "unverified_incentive"
    assert stacked["amount"] is None


def test_incentive_requires_matching_scope_and_active_effective_dates():
    schedule = initial_incentive_schedules()[0].model_copy(
        update={"review_status": "approved", "reviewer_id": "reviewer-1"}
    )
    shipment = sample_shipment(hs_code="03061711")
    result = calculate_incentive(
        [schedule],
        shipment,
        scheme="RoDTEP",
        event_date=date(2027, 1, 1),
        export_type="DTA",
        fob_value_inr=Decimal("100"),
        quantity_kg=Decimal("1"),
        other_schemes=[],
    )
    assert result["status"] == "unverified_incentive"
    assert result["amount"] is None

    expired = calculate_incentive(
        [schedule],
        sample_shipment(),
        scheme="RoDTEP",
        event_date=date(2027, 1, 1),
        export_type="DTA",
        fob_value_inr=Decimal("100"),
        quantity_kg=Decimal("1"),
        other_schemes=[],
    )
    assert expired["status"] == "not_eligible"

    excluded = schedule.model_copy(update={"excluded_schemes": ["RoSCTL"]})
    excluded_result = calculate_incentive(
        [excluded],
        sample_shipment(),
        scheme="RoDTEP",
        event_date=date(2026, 12, 1),
        export_type="DTA",
        fob_value_inr=Decimal("100"),
        quantity_kg=Decimal("1"),
        other_schemes=["RoSCTL"],
    )
    assert excluded_result["status"] == "not_eligible"

    terms_unmodeled = schedule.model_copy(update={"exclusions": ["Excludes special product category"]})
    unmodeled_result = calculate_incentive(
        [terms_unmodeled],
        sample_shipment(),
        scheme="RoDTEP",
        event_date=date(2026, 12, 1),
        export_type="DTA",
        fob_value_inr=Decimal("100"),
        quantity_kg=Decimal("1"),
        other_schemes=[],
    )
    assert unmodeled_result["status"] == "unverified_incentive"
    assert unmodeled_result["amount"] is None

    stale = schedule.model_copy(update={"source_status": "stale"})
    stale_result = calculate_incentive(
        [stale],
        sample_shipment(),
        scheme="RoDTEP",
        event_date=date(2026, 12, 1),
        export_type="DTA",
        fob_value_inr=Decimal("100"),
        quantity_kg=Decimal("1"),
        other_schemes=[],
    )
    assert stale_result["status"] == "unverified_incentive"
    assert stale_result["amount"] is None


def test_tithi_proposed_rule_stays_unverifiable_and_version_change_is_explained():
    shipment = sample_shipment()
    proposed = StatutoryRule(
        id="pending-rule",
        rule_family_id="rule-family",
        rule_name="Pending notification",
        jurisdiction="India",
        effective_from=date(2026, 10, 1),
        effective_to=date(2026, 12, 31),
        source_url="https://content.dgft.gov.in/notification.pdf",
        notification_reference="DGFT test notification",
        verified_on=date(2026, 10, 1),
        requirement="New document required",
        conditions=["Condition A"],
        review_status="proposed",
        source_status="verified",
    )
    assert rule_status_for_shipment(proposed, shipment, date(2026, 10, 1)) == "unverifiable"

    approved = proposed.model_copy(update={"review_status": "approved"})
    next_version = StatutoryRule(
        **{
            **approved.model_dump(mode="python"),
            "id": "pending-rule-v2",
            "version_number": 2,
            "previous_version_id": approved.id,
            "effective_from": date(2026, 11, 1),
            "conditions": ["Condition B"],
        }
    )
    replay = replay_rules(
        [approved, next_version],
        shipment,
        date(2026, 10, 31),
        date(2026, 11, 1),
    )
    version_change = next(item for item in replay["changes"] if item["rule_id"] == next_version.id)
    assert version_change["change"] == "newly_applicable"
    assert version_change["explanation"]["source_url"] == str(next_version.source_url)
    assert version_change["explanation"]["changed_conditions"] == [
        {"field": "conditions", "before": ["Condition A"], "after": ["Condition B"]},
    ]


def test_only_approved_explicit_supersession_expires_the_previous_rule():
    shipment = sample_shipment()
    previous = StatutoryRule(
        id="previous-version",
        rule_family_id="version-family",
        rule_name="Previous rule",
        jurisdiction="India",
        effective_from=date(2026, 10, 1),
        source_url="https://content.dgft.gov.in/previous.pdf",
        notification_reference="DGFT previous",
        verified_on=date(2026, 10, 1),
        requirement="Previous requirement",
        review_status="approved",
        source_status="verified",
    )
    proposed_successor = StatutoryRule(
        id="proposed-successor",
        rule_family_id="version-family",
        previous_version_id=previous.id,
        supersedes_rule_id=previous.id,
        rule_name="Proposed successor",
        jurisdiction="India",
        effective_from=date(2026, 11, 1),
        source_url="https://content.dgft.gov.in/proposed.pdf",
        notification_reference="DGFT proposed",
        verified_on=date(2026, 10, 30),
        requirement="Proposed requirement",
        review_status="proposed",
        source_status="verified",
    )
    assert rule_status_for_shipment(
        previous,
        shipment,
        date(2026, 11, 1),
        rule_versions=[previous, proposed_successor],
    ) == "applicable"

    approved_successor = proposed_successor.model_copy(update={"review_status": "approved"})
    replay = replay_rules(
        [previous, approved_successor],
        shipment,
        date(2026, 10, 31),
        date(2026, 11, 1),
    )
    assert {item["rule_id"]: item["change"] for item in replay["changes"]} == {
        previous.id: "expired",
        approved_successor.id: "newly_applicable",
    }
