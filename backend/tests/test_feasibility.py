from datetime import date

import pytest

from app.domain.feasibility import InvalidDependencyGraph, plan_feasibility
from app.models import FeasibilityPlanInput


def test_backward_schedule_computes_slack_and_critical_path():
    plan = FeasibilityPlanInput(
        planning_date=date(2026, 1, 1),
        deadline=date(2026, 1, 10),
        tasks=[
            {"id": "materials", "name": "Procure materials", "duration_days": 2, "provenance": "USER_INPUT"},
            {"id": "production", "name": "Production", "duration_days": 4, "provenance": "VERIFIED", "depends_on": ["materials"]},
            {"id": "qc", "name": "Quality testing", "duration_days": 2, "provenance": "USER_INPUT", "depends_on": ["production"]},
        ],
    )
    result = plan_feasibility(plan)
    assert result["status"] == "feasible"
    assert result["critical_path"] == ["materials", "production", "qc"]
    assert result["milestones"][0]["latest_start"] == "2026-01-02"
    assert result["milestones"][0]["slack_days"] == 1


def test_typical_duration_is_labelled_at_risk():
    plan = FeasibilityPlanInput(
        planning_date=date(2026, 1, 1),
        deadline=date(2026, 1, 5),
        tasks=[
            {"id": "packing", "name": "Packing", "duration_days": 2, "provenance": "TYPICAL"},
        ],
    )
    result = plan_feasibility(plan)
    assert result["status"] == "at_risk"
    assert "typical planning assumption" in result["assumptions"][0]


def test_unknown_duration_abstains_instead_of_claiming_feasible():
    plan = FeasibilityPlanInput(
        planning_date=date(2026, 1, 1),
        deadline=date(2026, 1, 5),
        tasks=[
            {"id": "production", "name": "Production", "duration_days": None, "provenance": "UNVERIFIABLE"},
        ],
    )
    result = plan_feasibility(plan)
    assert result["status"] == "unverifiable"
    assert result["milestones"][0]["latest_start"] is None


@pytest.mark.parametrize(
    "tasks",
    [
        [
            {"id": "a", "name": "A", "duration_days": 1, "provenance": "USER_INPUT", "depends_on": ["b"]},
            {"id": "b", "name": "B", "duration_days": 1, "provenance": "USER_INPUT", "depends_on": ["a"]},
        ],
        [
            {"id": "a", "name": "A", "duration_days": 1, "provenance": "USER_INPUT", "depends_on": ["missing"]},
        ],
    ],
)
def test_invalid_dependency_graph_is_rejected(tasks):
    plan = FeasibilityPlanInput(
        planning_date=date(2026, 1, 1),
        deadline=date(2026, 1, 5),
        tasks=tasks,
    )
    with pytest.raises(InvalidDependencyGraph):
        plan_feasibility(plan)
