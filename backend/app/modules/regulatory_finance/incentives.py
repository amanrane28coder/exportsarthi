from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

from app.models import IncentiveSchedule, Shipment


def _scope_match(values: list[str], shipment_value: str | None, *, prefix: bool = False) -> bool:
    if not values:
        return True
    if not shipment_value:
        return False
    candidate = shipment_value.strip().casefold()
    if prefix:
        return any(candidate.startswith(value.strip().casefold()) for value in values)
    return any(candidate == value.strip().casefold() for value in values)


def calculate_incentive(
    schedules: list[IncentiveSchedule],
    shipment: Shipment,
    *,
    scheme: str,
    event_date: date,
    export_type: str,
    fob_value_inr: Decimal,
    quantity_kg: Decimal,
    other_schemes: list[str],
) -> dict:
    matching = [
        schedule
        for schedule in schedules
        if schedule.scheme == scheme
        and _scope_match(schedule.hs_code_scope, shipment.hs_code, prefix=True)
        and _scope_match(schedule.destination_scope, shipment.destination_country)
    ]
    base = {
        "scheme": scheme,
        "event_date": event_date.isoformat(),
        "shipment_id": str(shipment.id),
    }
    if not matching:
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": "INR",
            "reason": "No verified schedule matches the shipment HS code and destination.",
        }

    active = [
        schedule
        for schedule in matching
        if schedule.effective_from <= event_date
        and (schedule.effective_to is None or event_date <= schedule.effective_to)
    ]
    if not active:
        return {
            **base,
            "status": "not_eligible",
            "amount": None,
            "currency": "INR",
            "reason": "The source-backed schedule does not cover this event date.",
        }

    active.sort(key=lambda schedule: schedule.effective_from, reverse=True)
    schedule = active[0]
    if len(active) > 1 and active[0].effective_from == active[1].effective_from:
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": "INR",
            "reason": "Multiple schedule versions are effective on the event date.",
        }
    if schedule.source_status != "verified" or schedule.review_status != "approved":
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": schedule.currency,
            "schedule_id": schedule.id,
            "source_url": str(schedule.source_url),
            "notification_reference": schedule.notification_reference,
            "source_verified_on": schedule.verified_on.isoformat(),
            "reason": "The schedule source or human approval is not complete.",
        }
    if export_type not in schedule.eligible_export_types:
        return {
            **base,
            "status": "not_eligible",
            "amount": None,
            "currency": schedule.currency,
            "schedule_id": schedule.id,
            "reason": "The verified schedule does not include this export category.",
        }
    if schedule.exclusions:
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": schedule.currency,
            "schedule_id": schedule.id,
            "reason": "The schedule contains exclusions that are not represented by the supported calculation inputs.",
        }
    if any(other in schedule.excluded_schemes for other in other_schemes):
        return {
            **base,
            "status": "not_eligible",
            "amount": None,
            "currency": schedule.currency,
            "schedule_id": schedule.id,
            "reason": "The verified schedule excludes one or more selected schemes.",
        }
    if any(other not in schedule.stackable_with for other in other_schemes):
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": schedule.currency,
            "schedule_id": schedule.id,
            "reason": "Scheme stacking is not verified for the selected combination.",
        }
    if schedule.currency != "INR":
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": schedule.currency,
            "schedule_id": schedule.id,
            "reason": "The supported calculation currently requires an INR schedule.",
        }
    if schedule.unit.casefold() not in {"kg", "kilogram", "kilograms"}:
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": schedule.currency,
            "schedule_id": schedule.id,
            "reason": "The selected schedule unit is not supported by the kilogram calculation input.",
        }

    try:
        percentage_amount = (
            fob_value_inr * schedule.rate_percent / Decimal(100)
            if schedule.rate_percent is not None
            else None
        )
        unit_capped_amount = (
            quantity_kg * schedule.cap_per_unit
            if schedule.cap_per_unit is not None
            else None
        )
    except InvalidOperation:
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": "INR",
            "schedule_id": schedule.id,
            "reason": "The supplied amount or quantity is not a valid decimal.",
        }

    candidates = [value for value in (percentage_amount, unit_capped_amount) if value is not None]
    if not candidates:
        return {
            **base,
            "status": "unverified_incentive",
            "amount": None,
            "currency": "INR",
            "schedule_id": schedule.id,
            "source_url": str(schedule.source_url),
            "notification_reference": schedule.notification_reference,
            "source_verified_on": schedule.verified_on.isoformat(),
            "reason": "The schedule has neither a rate percentage nor a per-unit cap to price.",
        }
    amount = min(candidates).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    formula_parts = []
    if schedule.rate_percent is not None:
        formula_parts.append(f"FOB_INR {fob_value_inr} * {schedule.rate_percent}% / 100")
    if schedule.cap_per_unit is not None:
        formula_parts.append(f"{quantity_kg} kg * {schedule.cap_per_unit} INR/kg")
    formula = f"min({', '.join(formula_parts)})" if len(formula_parts) > 1 else formula_parts[0]
    return {
        **base,
        "status": "verified_incentive",
        "amount": format(amount, "f"),
        "currency": "INR",
        "formula": formula,
        "schedule_id": schedule.id,
        "source_url": str(schedule.source_url),
        "notification_reference": schedule.notification_reference,
        "source_verified_on": schedule.verified_on.isoformat(),
        "source_excerpt": schedule.source_excerpt,
    }
