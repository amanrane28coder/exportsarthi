from decimal import Decimal, InvalidOperation

from app.models import PenaltyTerms


def _decimal_text(value: Decimal) -> str:
    rendered = format(value, "f")
    if "." not in rendered:
        return f"{rendered}.00"
    return rendered


def _daily_amount(
    terms: PenaltyTerms,
    base_amount: Decimal,
    delay_days: int,
) -> tuple[Decimal, str]:
    billable_days = max(0, delay_days - terms.grace_period_days)
    if terms.penalty_type == "daily_percentage":
        if terms.rate_percent_per_day is None:
            raise ValueError("A daily penalty requires an explicit daily percentage")
        amount = base_amount * terms.rate_percent_per_day * Decimal(billable_days) / Decimal(100)
        formula = (
            f"{base_amount} * {terms.rate_percent_per_day}% * {billable_days} billable day(s)"
        )
        return amount, formula

    amount = Decimal(0)
    covered_days = 0
    for tier in terms.tiers:
        end_day = tier.through_delay_day or billable_days
        days_in_tier = max(0, min(billable_days, end_day) - tier.from_delay_day + 1)
        if days_in_tier:
            amount += base_amount * tier.rate_percent_per_day * Decimal(days_in_tier) / Decimal(100)
            covered_days += days_in_tier
    if covered_days != billable_days:
        raise ValueError("Tiered penalty inputs do not cover every billable delay day")
    return amount, f"tiered percentage on {base_amount}; {billable_days} billable day(s)"


def calculate_penalty(
    terms: PenaltyTerms,
    *,
    contract_value: str | None,
    shipment_value: str | None,
    shipment_currency: str | None,
    delay_days: int | None,
) -> tuple[str, str]:
    if shipment_currency is not None and terms.currency != shipment_currency:
        raise ValueError("Penalty currency must match shipment currency; no FX conversion is applied")
    if terms.penalty_type in {"daily_percentage", "tiered_daily_percentage"}:
        if delay_days is None:
            raise ValueError("Delay days are required for daily penalties")
        raw_base = contract_value if terms.base == "contract_value" else shipment_value
        if raw_base is None:
            raise ValueError("The selected penalty value base is not available on the shipment")
        try:
            base_amount = Decimal(raw_base)
        except InvalidOperation as exc:
            raise ValueError("The selected shipment value is not a valid decimal amount") from exc
        if not base_amount.is_finite() or base_amount < 0:
            raise ValueError("The selected shipment value must be finite and non-negative")
        amount, formula = _daily_amount(terms, base_amount, delay_days)
    elif terms.penalty_type in {"fixed", "documentary"}:
        if terms.fixed_amount is None:
            raise ValueError("An explicit fixed amount is required")
        amount = terms.fixed_amount
        formula = f"fixed contractual amount {terms.fixed_amount}"
    else:
        if terms.amount_per_unit is None or terms.shortfall_quantity is None:
            raise ValueError("Shortfall quantity and amount per unit are required")
        amount = terms.amount_per_unit * terms.shortfall_quantity
        formula = f"{terms.amount_per_unit} per unit * {terms.shortfall_quantity} shortfall units"

    if terms.cap_amount is not None:
        amount = min(amount, terms.cap_amount)
        formula += f"; capped at {terms.cap_amount} {terms.currency}"
    if terms.cap_percent_of_base is not None:
        raw_base = contract_value if terms.base == "contract_value" else shipment_value
        if raw_base is None:
            raise ValueError("A percentage-of-base cap requires the selected shipment value")
        try:
            cap_base = Decimal(raw_base)
        except InvalidOperation as exc:
            raise ValueError("The selected cap base is not a valid decimal amount") from exc
        if not cap_base.is_finite() or cap_base < 0:
            raise ValueError("The selected cap base must be finite and non-negative")
        percentage_cap = cap_base * terms.cap_percent_of_base / Decimal(100)
        amount = min(amount, percentage_cap)
        formula += f"; capped at {terms.cap_percent_of_base}% of {cap_base} {terms.currency} ({percentage_cap})"
    return _decimal_text(amount), f"Decimal arithmetic: {formula}"


def combine_penalties(amounts: list[Decimal], interaction: str) -> Decimal | None:
    if interaction == "unresolved":
        return None
    if interaction == "single":
        if len(amounts) != 1:
            raise ValueError("Single-clause calculation received multiple clauses")
        return amounts[0]
    if not amounts:
        raise ValueError("At least one priced clause is required")
    if interaction == "additive":
        return sum(amounts, Decimal(0))
    if interaction == "maximum":
        return max(amounts)
    raise ValueError("Unsupported penalty interaction")
