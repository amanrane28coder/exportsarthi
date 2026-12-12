from decimal import Decimal

from app.domain.money import calculate_daily_penalty, parse_penalty_clause


def test_explicit_daily_contract_value_penalty_is_parsed():
    rate, priced = parse_penalty_clause(
        "Penalty is 1.25% per day of contract value for late delivery."
    )
    assert priced is True
    assert rate == Decimal("1.25")


def test_incomplete_penalty_terms_remain_unpriced():
    rate, priced = parse_penalty_clause("Late delivery may incur a penalty.")
    assert priced is False
    assert rate is None


def test_penalty_calculation_preserves_decimal_precision():
    amount = calculate_daily_penalty("21000", Decimal("1"), 2)
    assert amount == "420.00"
    fractional = calculate_daily_penalty("21000.10", Decimal("1.25"), 2)
    assert fractional == "525.0025"


def test_invalid_or_missing_base_does_not_create_amount():
    assert calculate_daily_penalty(None, Decimal("1"), 2) is None
    assert calculate_daily_penalty("not-money", Decimal("1"), 2) is None
