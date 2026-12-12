import re
from decimal import Decimal, InvalidOperation


def has_penalty_clause(clause: str) -> bool:
    return bool(
        re.search(
            r"\b(?:penalt(?:y|ies)|liquidated damages|late fee|late charge|deduction)\b",
            clause,
            re.IGNORECASE,
        )
    )


def parse_penalty_clause(clause: str) -> tuple[Decimal | None, bool]:
    penalty_present = has_penalty_clause(clause)
    rates = re.findall(r"(\d+(?:\.\d+)?)\s*%", clause)
    daily = bool(re.search(r"\b(?:per day|each day|daily)\b", clause, re.IGNORECASE))
    explicit_base = bool(
        re.search(
            r"\b(?:of|on)\s+(?:the\s+)?(?:contract|invoice|order|shipment)\s+(?:value|amount)\b",
            clause,
            re.IGNORECASE,
        )
    )
    if not penalty_present or not daily or not explicit_base or len(rates) != 1:
        return None, False
    try:
        percentage = Decimal(rates[0])
    except InvalidOperation:
        return None, False
    if not percentage.is_finite() or percentage < 0:
        return None, False
    return percentage, True


def calculate_daily_penalty(
    contract_value: str | None,
    penalty_percent: Decimal,
    delay_days: int,
) -> str | None:
    if contract_value is None:
        return None
    try:
        base = Decimal(contract_value)
    except InvalidOperation:
        return None
    if not base.is_finite() or base < 0:
        return None
    amount = base * penalty_percent * Decimal(delay_days) / Decimal(100)
    decimals = max(2, -amount.as_tuple().exponent)
    return f"{amount:.{decimals}f}"
