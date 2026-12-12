import json
from collections import defaultdict
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from app.models import Amendment, ExtractedFact, Obligation


def _stable_value(value: Any) -> str:
    return json.dumps(value, sort_keys=True, default=str)


def _display_value(fact: ExtractedFact) -> Any:
    return fact.normalized_value if fact.normalized_value is not None else fact.proposed_value


def compare_fact_versions(
    previous_facts: list[ExtractedFact],
    current_facts: list[ExtractedFact],
) -> tuple[list[dict[str, Any]], list[str]]:
    previous_by_field: dict[str, list[ExtractedFact]] = defaultdict(list)
    current_by_field: dict[str, list[ExtractedFact]] = defaultdict(list)
    for fact in previous_facts:
        previous_by_field[fact.field_name].append(fact)
    for fact in current_facts:
        current_by_field[fact.field_name].append(fact)

    changes: list[dict[str, Any]] = []
    conflicts: list[str] = []
    for field_name in sorted(previous_by_field.keys() | current_by_field.keys()):
        old_facts = previous_by_field.get(field_name, [])
        new_facts = current_by_field.get(field_name, [])
        old_values = {_stable_value(_display_value(fact)) for fact in old_facts}
        new_values = {_stable_value(_display_value(fact)) for fact in new_facts}
        if len(old_values) > 1:
            conflicts.append(f"Previous version contains conflicting values for {field_name}.")
        if len(new_values) > 1:
            conflicts.append(f"Current version contains conflicting values for {field_name}.")
        if old_values == new_values:
            continue

        old_fact = old_facts[0] if old_facts else None
        new_fact = new_facts[0] if new_facts else None
        changes.append(
            {
                "field_name": field_name,
                "old_value": _display_value(old_fact) if old_fact else None,
                "new_value": _display_value(new_fact) if new_fact else None,
                "old_source": old_fact.source.model_dump(mode="json") if old_fact else None,
                "new_source": new_fact.source.model_dump(mode="json") if new_fact else None,
                "old_fact_id": str(old_fact.id) if old_fact else None,
                "new_fact_id": str(new_fact.id) if new_fact else None,
            }
        )
    return changes, conflicts


def _obligation_mentions_value(obligation: Obligation, value: Any) -> bool:
    if value is None:
        return False
    phrase = str(value).strip().casefold()
    if not phrase:
        return False
    return phrase in f"{obligation.requirement}\n{obligation.source.quoted_text}".casefold()


def build_amendment_candidate(
    *,
    shipment_id: UUID,
    previous_document_id: UUID,
    current_document_id: UUID,
    received_at: datetime,
    previous_facts: list[ExtractedFact],
    current_facts: list[ExtractedFact],
    previous_obligations: list[Obligation],
    relationship_explicit: bool,
) -> tuple[Amendment | None, list[str]]:
    changes, conflicts = compare_fact_versions(previous_facts, current_facts)
    if not changes:
        return None, conflicts

    candidate_ids: set[UUID] = set()
    for changed_field in changes:
        old_value = changed_field["old_value"]
        field_candidates = [
            obligation
            for obligation in previous_obligations
            if obligation.source.document_id == str(previous_document_id)
            and _obligation_mentions_value(obligation, old_value)
        ]
        field_candidate_ids = [item.id for item in field_candidates]
        changed_field["candidate_supersession_ids"] = [
            str(candidate_id) for candidate_id in field_candidate_ids
        ]
        candidate_ids.update(field_candidate_ids)

    if not relationship_explicit:
        conflicts.append("Version predecessor was inferred; a reviewer must confirm the relationship.")
    if not candidate_ids:
        conflicts.append("No unique prior obligation could be linked to the changed fields.")
    if len(candidate_ids) > 1:
        conflicts.append("Multiple prior obligations may be affected by this amendment.")

    candidate = next(iter(candidate_ids)) if len(candidate_ids) == 1 else None
    return (
        Amendment(
            id=uuid4(),
            source_document_id=current_document_id,
            received_at=received_at,
            changed_fields=[
                {
                    **change,
                    "previous_document_id": str(previous_document_id),
                    "current_document_id": str(current_document_id),
                }
                for change in changes
            ],
            candidate_supersession=candidate,
            confirmed_supersession=None,
            resolution_status=(
                "proposed" if candidate is not None and not conflicts else "needs_review"
            ),
        ),
        conflicts,
    )
