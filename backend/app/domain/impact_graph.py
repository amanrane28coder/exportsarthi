from collections import defaultdict, deque
from typing import Any
from uuid import UUID

from app.models import Amendment, Document, Evaluation, FinancialExposure, Obligation, Shipment, StatutoryRule


class ImpactGraphError(ValueError):
    pass


def build_impact_graph(
    shipment: Shipment,
    documents: list[Document],
    obligations: list[Obligation],
    amendments: list[Amendment],
    feasibility: dict[str, Any] | None,
    rules: list[StatutoryRule],
    exposures: list[FinancialExposure],
    evaluation: Evaluation,
) -> dict[str, Any]:
    shipment_node = f"shipment:{shipment.id}"
    nodes: list[dict[str, Any]] = [{
        "id": shipment_node,
        "type": "shipment",
        "label": shipment.shipment_reference or shipment.product_description,
        "status": evaluation.verdict,
        "metadata": {"destination_country": shipment.destination_country},
    }]
    edges: list[dict[str, str]] = []
    edge_ids: set[str] = set()
    obligation_ids = {item.id for item in obligations}

    def add_edge(source: str, target: str, relationship: str) -> None:
        edge_id = f"edge:{source}:{target}:{relationship}"
        if edge_id in edge_ids:
            return
        edge_ids.add(edge_id)
        edges.append({
            "id": edge_id,
            "source": source,
            "target": target,
            "relationship": relationship,
        })

    for document in documents:
        document_node = f"document:{document.id}"
        nodes.append({
            "id": document_node,
            "type": "document",
            "label": document.filename,
            "status": document.processing_status,
            "metadata": document.model_dump(mode="json"),
        })
        add_edge(document_node, shipment_node, "belongs_to")

    for obligation in obligations:
        obligation_node = f"obligation:{obligation.id}"
        nodes.append({
            "id": obligation_node,
            "type": "obligation",
            "label": obligation.requirement,
            "status": obligation.confirmation_status,
            "source": obligation.source.model_dump(mode="json"),
            "metadata": {
                "obligation_type": obligation.obligation_type,
                "fulfilment_status": obligation.fulfilment_status,
                "fulfilment_evidence": (
                    obligation.fulfilment_evidence.model_dump(mode="json")
                    if obligation.fulfilment_evidence
                    else None
                ),
                "fulfilment_reviews": [
                    review.model_dump(mode="json")
                    for review in obligation.fulfilment_reviews
                ],
            },
        })
        add_edge(obligation_node, shipment_node, "affects_readiness")
        document_node = f"document:{obligation.source.document_id}"
        if any(str(document.id) == obligation.source.document_id for document in documents):
            add_edge(document_node, obligation_node, "supports")
        fulfilment_evidence = [
            review.evidence for review in obligation.fulfilment_reviews
        ]
        if not fulfilment_evidence and obligation.fulfilment_evidence:
            fulfilment_evidence = [obligation.fulfilment_evidence]
        for evidence in fulfilment_evidence:
            evidence_document_node = f"document:{evidence.document_id}"
            if any(
                str(document.id) == evidence.document_id
                for document in documents
            ):
                add_edge(evidence_document_node, obligation_node, "supports_fulfilment")

    for amendment in amendments:
        amendment_node = f"amendment:{amendment.id}"
        nodes.append({
            "id": amendment_node,
            "type": "amendment",
            "label": f"Amendment received {amendment.received_at.date().isoformat()}",
            "status": amendment.resolution_status,
            "metadata": amendment.model_dump(mode="json"),
        })
        document_node = f"document:{amendment.source_document_id}"
        if any(document.id == amendment.source_document_id for document in documents):
            add_edge(document_node, amendment_node, "evidences")
        for change in amendment.changed_fields:
            prior_id = change.get("prior_obligation_id")
            proposed_id = change.get("proposed_obligation_id")
            if prior_id and UUID(prior_id) in obligation_ids:
                add_edge(amendment_node, f"obligation:{prior_id}", "resolves")
            if proposed_id and UUID(proposed_id) in obligation_ids:
                add_edge(amendment_node, f"obligation:{proposed_id}", "proposes")
            if (
                amendment.resolution_status == "confirmed"
                and prior_id
                and proposed_id
                and UUID(prior_id) in obligation_ids
                and UUID(proposed_id) in obligation_ids
            ):
                add_edge(f"obligation:{prior_id}", f"obligation:{proposed_id}", "superseded_by")

    if feasibility:
        for milestone in feasibility.get("milestones", []):
            milestone_id = milestone.get("id") or milestone.get("external_id")
            if not milestone_id:
                continue
            milestone_node = f"milestone:{milestone_id}"
            nodes.append({
                "id": milestone_node,
                "type": "milestone",
                "label": milestone.get("name", milestone_id),
                "status": feasibility.get("status", "unverifiable"),
                "metadata": milestone,
            })
            add_edge(milestone_node, shipment_node, "contributes_to_feasibility")
        for dependency in feasibility.get("dependencies", []):
            source = f"milestone:{dependency['source']}"
            target = f"milestone:{dependency['target']}"
            add_edge(source, target, dependency.get("kind", "prerequisite"))

    for rule in rules:
        hs_matches = (
            True if not rule.hs_code_scope
            else None if not shipment.hs_code
            else any(shipment.hs_code.lower().startswith(value.lower()) for value in rule.hs_code_scope)
        )
        destination_matches = (
            True if not rule.destination_scope
            else None if not shipment.destination_country
            else any(
                shipment.destination_country.strip().lower() == value.strip().lower()
                for value in rule.destination_scope
            )
        )
        if hs_matches is False or destination_matches is False:
            continue
        rule_node = f"rule:{rule.id}"
        nodes.append({
            "id": rule_node,
            "type": "statutory_rule",
            "label": rule.rule_name,
            "status": (
                "review_pending"
                if rule.review_status != "approved"
                else "event_date_required"
                if hs_matches is True and destination_matches is True
                else "scope_unverifiable"
            ),
            "metadata": {
                "source_url": str(rule.source_url),
                "notification_reference": rule.notification_reference,
                "verified_on": rule.verified_on.isoformat(),
                "source_status": rule.source_status,
                "review_status": rule.review_status,
                "version_number": rule.version_number,
                "previous_version_id": rule.previous_version_id,
                "supersedes_rule_id": rule.supersedes_rule_id,
                "effective_from": rule.effective_from.isoformat() if rule.effective_from else None,
                "effective_to": rule.effective_to.isoformat() if rule.effective_to else None,
            },
        })
        add_edge(rule_node, shipment_node, "potentially_applies")

    for exposure in exposures:
        exposure_node = f"exposure:{exposure.id}"
        nodes.append({
            "id": exposure_node,
            "type": "financial_exposure",
            "label": (
                f"{exposure.currency or 'Unpriced'} {exposure.amount}"
                if exposure.amount is not None
                else exposure.exposure_type.replace("_", " ")
            ),
            "status": exposure.exposure_type,
            "source": exposure.source.model_dump(mode="json") if exposure.source else None,
            "metadata": exposure.model_dump(mode="json"),
        })
        if exposure.obligation_id:
            add_edge(f"obligation:{exposure.obligation_id}", exposure_node, "creates_exposure")

    evaluation_node = f"evaluation:{evaluation.id}"
    nodes.append({
        "id": evaluation_node,
        "type": "evaluation",
        "label": f"Evaluation {evaluation.evaluated_at.isoformat()}",
        "status": evaluation.verdict,
        "metadata": {
            "ruleset_version": evaluation.ruleset_version,
            "blocker_count": len(evaluation.blockers),
            "warning_count": len(evaluation.warnings),
            "unverifiable_count": len(evaluation.unverifiable_items),
        },
    })
    add_edge(shipment_node, evaluation_node, "evaluated_as")

    graph = {"nodes": nodes, "edges": edges}
    validate_acyclic(graph)
    return graph


def validate_acyclic(graph: dict[str, Any]) -> None:
    node_ids = {node["id"] for node in graph["nodes"]}
    adjacency: dict[str, list[str]] = defaultdict(list)
    indegree = {node_id: 0 for node_id in node_ids}
    for edge in graph["edges"]:
        source, target = edge["source"], edge["target"]
        if source not in node_ids or target not in node_ids:
            raise ImpactGraphError(f"Edge references a missing node: {source} -> {target}")
        adjacency[source].append(target)
        indegree[target] += 1

    ready = deque(node_id for node_id, degree in indegree.items() if degree == 0)
    visited = 0
    while ready:
        node_id = ready.popleft()
        visited += 1
        for target in adjacency[node_id]:
            indegree[target] -= 1
            if indegree[target] == 0:
                ready.append(target)
    if visited != len(node_ids):
        raise ImpactGraphError("Impact graph contains a cycle")


def trace_impacts(
    graph: dict[str, Any],
    changed_node_ids: list[str],
    max_nodes: int = 500,
) -> list[str]:
    if max_nodes < 1:
        raise ImpactGraphError("max_nodes must be positive")
    node_ids = {node["id"] for node in graph["nodes"]}
    if any(node_id not in node_ids for node_id in changed_node_ids):
        raise ImpactGraphError("Changed node ID is not present in the impact graph")
    validate_acyclic(graph)

    adjacency: dict[str, list[str]] = defaultdict(list)
    for edge in graph["edges"]:
        adjacency[edge["source"]].append(edge["target"])
    ordered = list(dict.fromkeys(changed_node_ids))
    visited = set(ordered)
    queue = deque(ordered)
    while queue:
        current = queue.popleft()
        for target in adjacency[current]:
            if target in visited:
                continue
            if len(visited) >= max_nodes:
                raise ImpactGraphError(f"Impact traversal exceeded the {max_nodes}-node limit")
            visited.add(target)
            ordered.append(target)
            queue.append(target)
    return ordered
