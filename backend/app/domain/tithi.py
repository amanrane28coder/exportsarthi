from datetime import date

from app.models import Evaluation, Finding, Shipment, StatutoryRule


def _scope_match(values: list[str], shipment_value: str | None, *, prefix: bool = False) -> bool | None:
    if not values:
        return True
    if not shipment_value:
        return None
    candidate = shipment_value.strip().lower()
    if prefix:
        return any(candidate.startswith(value.strip().lower()) for value in values)
    return any(candidate == value.strip().lower() for value in values)


def rule_status_for_shipment(
    rule: StatutoryRule,
    shipment: Shipment,
    event_date: date,
) -> str:
    if event_date < rule.effective_from or (rule.effective_to and event_date > rule.effective_to):
        return "not_applicable"

    hs_match = _scope_match(rule.hs_code_scope, shipment.hs_code, prefix=True)
    destination_match = _scope_match(rule.destination_scope, shipment.destination_country)
    if hs_match is False or destination_match is False:
        return "not_applicable"
    if hs_match is None or destination_match is None:
        return "unverifiable"
    if rule.source_status != "verified":
        return "unverifiable"
    return "applicable"


def tithi_findings(
    rules: list[StatutoryRule],
    shipment: Shipment,
    event_date: date,
) -> tuple[list[Finding], list[dict]]:
    findings: list[Finding] = []
    applicable: list[dict] = []
    for rule in rules:
        status = rule_status_for_shipment(rule, shipment, event_date)
        if status == "not_applicable":
            continue
        applicable.append({"rule_id": rule.id, "status": status, "rule": rule})
        if status == "applicable":
            message = f"Applicable statutory requirement requires evidence review: {rule.rule_name}."
            code = "TITHI_EVIDENCE_UNVERIFIED"
        else:
            message = f"Statutory rule applicability needs review: {rule.rule_name}."
            code = "TITHI_RULE_UNVERIFIABLE"
        findings.append(Finding(
            code=code,
            message=message,
            severity="unverifiable",
            basis=f"{rule.notification_reference} · {rule.source_url}",
        ))
    return findings, applicable


def evaluate_at_event_date(
    base_evaluation: Evaluation,
    rules: list[StatutoryRule],
    shipment: Shipment,
    event_date: date,
) -> Evaluation:
    findings, _ = tithi_findings(rules, shipment, event_date)
    result = base_evaluation.model_copy(update={
        "unverifiable_items": [*base_evaluation.unverifiable_items, *findings],
    })
    if findings and result.verdict in {"ready_to_file", "ready_with_warnings"}:
        result = result.model_copy(update={"verdict": "needs_review"})
    return result


def replay_rules(
    rules: list[StatutoryRule],
    shipment: Shipment,
    event_date_from: date,
    event_date_to: date,
) -> dict:
    before = {
        rule.id: rule_status_for_shipment(rule, shipment, event_date_from)
        for rule in rules
    }
    after = {
        rule.id: rule_status_for_shipment(rule, shipment, event_date_to)
        for rule in rules
    }
    changes = []
    for rule in rules:
        old_status = before[rule.id]
        new_status = after[rule.id]
        if old_status == new_status:
            continue
        if new_status == "applicable":
            change = "newly_applicable"
        elif old_status == "applicable":
            change = "expired"
        else:
            change = "applicability_changed"
        changes.append({
            "rule_id": rule.id,
            "change": change,
            "status_before": old_status,
            "status_after": new_status,
            "rule": rule,
        })
    return {
        "from_date": event_date_from.isoformat(),
        "to_date": event_date_to.isoformat(),
        "changes": changes,
    }
