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
    *,
    rule_versions: list[StatutoryRule] | None = None,
) -> str:
    if rule_versions:
        for superseding_rule in rule_versions:
            if (
                superseding_rule.supersedes_rule_id == rule.id
                and rule_status_for_shipment(superseding_rule, shipment, event_date) == "applicable"
            ):
                return "not_applicable"
    if rule.effective_from is None:
        return "unverifiable"
    if event_date < rule.effective_from or (rule.effective_to and event_date > rule.effective_to):
        return "not_applicable"

    hs_match = _scope_match(rule.hs_code_scope, shipment.hs_code, prefix=True)
    destination_match = _scope_match(rule.destination_scope, shipment.destination_country)
    if hs_match is False or destination_match is False:
        return "not_applicable"
    if hs_match is None or destination_match is None:
        return "unverifiable"
    if rule.source_status != "verified" or rule.review_status != "approved":
        return "unverifiable"
    return "applicable"


def tithi_findings(
    rules: list[StatutoryRule],
    shipment: Shipment,
    event_date: date,
) -> tuple[list[Finding], list[dict]]:
    findings: list[Finding] = []
    applicable: list[dict] = []
    if not rules:
        findings.append(Finding(
            code="TITHI_CATALOGUE_UNAVAILABLE",
            message="Statutory rule applicability cannot be verified because no rule catalogue is available.",
            severity="unverifiable",
            basis="No statutory rule records are registered for effective-dated evaluation.",
        ))
        return findings, applicable
    for rule in rules:
        status = rule_status_for_shipment(rule, shipment, event_date, rule_versions=rules)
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
            basis=(
                f"{rule.notification_reference} · {rule.source_url}; "
                f"review={rule.review_status}; conditions={'; '.join(rule.conditions) or rule.requirement}"
            ),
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
    if not rules:
        return {
            "from_date": event_date_from.isoformat(),
            "to_date": event_date_to.isoformat(),
            "catalogue_status": "unavailable",
            "catalogue_message": "No statutory rules are registered; an empty change list is not evidence of no rule changes.",
            "changes": [],
        }
    before = {
        rule.id: rule_status_for_shipment(rule, shipment, event_date_from, rule_versions=rules)
        for rule in rules
    }
    after = {
        rule.id: rule_status_for_shipment(rule, shipment, event_date_to, rule_versions=rules)
        for rule in rules
    }
    changes = []
    rules_by_id = {rule.id: rule for rule in rules}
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
        previous_version = rules_by_id.get(rule.previous_version_id or "")
        changed_conditions = []
        if previous_version:
            if previous_version.requirement != rule.requirement:
                changed_conditions.append({
                    "field": "requirement",
                    "before": previous_version.requirement,
                    "after": rule.requirement,
                })
            if previous_version.conditions != rule.conditions:
                changed_conditions.append({
                    "field": "conditions",
                    "before": previous_version.conditions,
                    "after": rule.conditions,
                })
            if previous_version.hs_code_scope != rule.hs_code_scope:
                changed_conditions.append({
                    "field": "hs_code_scope",
                    "before": previous_version.hs_code_scope,
                    "after": rule.hs_code_scope,
                })
            if previous_version.destination_scope != rule.destination_scope:
                changed_conditions.append({
                    "field": "destination_scope",
                    "before": previous_version.destination_scope,
                    "after": rule.destination_scope,
                })
        changes.append({
            "rule_id": rule.id,
            "change": change,
            "status_before": old_status,
            "status_after": new_status,
            "rule": rule,
            "explanation": {
                "notification_reference": rule.notification_reference,
                "source_url": str(rule.source_url),
                "publication_date": rule.publication_date.isoformat() if rule.publication_date else None,
                "effective_from": rule.effective_from.isoformat() if rule.effective_from else None,
                "effective_to": rule.effective_to.isoformat() if rule.effective_to else None,
                "review_status": rule.review_status,
                "conditions": rule.conditions,
                "previous_version_id": rule.previous_version_id,
                "supersedes_rule_id": rule.supersedes_rule_id,
                "changed_conditions": changed_conditions,
            },
        })
    return {
        "from_date": event_date_from.isoformat(),
        "to_date": event_date_to.isoformat(),
        "catalogue_status": "available",
        "catalogue_message": None,
        "changes": changes,
    }
