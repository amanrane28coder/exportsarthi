import pytest

from app.domain.impact_graph import ImpactGraphError, trace_impacts, validate_acyclic


def graph(edges):
    node_ids = {node for edge in edges for node in edge[:2]}
    return {
        "nodes": [{"id": node_id} for node_id in sorted(node_ids)],
        "edges": [
            {"id": f"{source}-{target}", "source": source, "target": target, "relationship": "depends_on"}
            for source, target in edges
        ],
    }


def test_impact_traversal_returns_bounded_deterministic_reachable_nodes():
    current = graph([("obligation:a", "obligation:b"), ("obligation:b", "exposure:c")])
    assert trace_impacts(current, ["obligation:a"]) == [
        "obligation:a",
        "obligation:b",
        "exposure:c",
    ]
    with pytest.raises(ImpactGraphError, match="limit"):
        trace_impacts(current, ["obligation:a"], max_nodes=2)


def test_impact_traversal_rejects_unknown_roots_and_cycles():
    current = graph([("a", "b"), ("b", "a")])
    with pytest.raises(ImpactGraphError, match="cycle"):
        validate_acyclic(current)
    with pytest.raises(ImpactGraphError, match="not present"):
        trace_impacts(graph([("a", "b")]), ["missing"])
