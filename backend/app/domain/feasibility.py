from collections import deque
from datetime import date, timedelta

from app.models import FeasibilityPlanInput


class InvalidDependencyGraph(ValueError):
    pass


def plan_feasibility(plan: FeasibilityPlanInput) -> dict:
    tasks = {task.id: task for task in plan.tasks}
    if len(tasks) != len(plan.tasks):
        raise InvalidDependencyGraph("Task identifiers must be unique")

    successors: dict[str, list[str]] = {task_id: [] for task_id in tasks}
    indegree = {task_id: 0 for task_id in tasks}
    for task in plan.tasks:
        if task.id in task.depends_on:
            raise InvalidDependencyGraph(f"Task {task.id} cannot depend on itself")
        for predecessor in task.depends_on:
            if predecessor not in tasks:
                raise InvalidDependencyGraph(f"Unknown prerequisite task: {predecessor}")
            successors[predecessor].append(task.id)
            indegree[task.id] += 1

    ready = deque(task.id for task in plan.tasks if indegree[task.id] == 0)
    order: list[str] = []
    while ready:
        task_id = ready.popleft()
        order.append(task_id)
        for successor in successors[task_id]:
            indegree[successor] -= 1
            if indegree[successor] == 0:
                ready.append(successor)
    if len(order) != len(tasks):
        raise InvalidDependencyGraph("Dependency graph contains a cycle")

    dependencies = [
        {"source": predecessor, "target": task.id, "kind": "prerequisite"}
        for task in plan.tasks
        for predecessor in task.depends_on
    ]
    unknown_duration = [
        task for task in plan.tasks
        if task.duration_days is None or task.provenance == "UNVERIFIABLE"
    ]
    if unknown_duration:
        return {
            "status": "unverifiable",
            "milestones": [
                {
                    "id": task.id,
                    "name": task.name,
                    "duration_days": task.duration_days,
                    "provenance": task.provenance,
                    "earliest_start": None,
                    "earliest_finish": None,
                    "latest_start": None,
                    "latest_finish": None,
                    "slack_days": None,
                    "status": "unverifiable",
                    "record_type": "task",
                    "external_id": task.id,
                }
                for task in plan.tasks
            ],
            "dependencies": dependencies,
            "critical_path": [],
            "assumptions": [
                f"Duration for {task.name} is missing or unverifiable."
                for task in unknown_duration
            ],
        }

    earliest_start: dict[str, date] = {}
    earliest_finish: dict[str, date] = {}
    longest_path_days: dict[str, int] = {}
    critical_predecessor: dict[str, str | None] = {}
    for task_id in order:
        task = tasks[task_id]
        start = max(
            [plan.planning_date, *(earliest_finish[item] for item in task.depends_on)]
        )
        earliest_start[task_id] = start
        earliest_finish[task_id] = start + timedelta(days=task.duration_days or 0)
        longest_predecessor = max(
            task.depends_on,
            key=lambda item: longest_path_days[item],
            default=None,
        )
        longest_path_days[task_id] = (
            longest_path_days[longest_predecessor] if longest_predecessor else 0
        ) + (task.duration_days or 0)
        critical_predecessor[task_id] = longest_predecessor

    latest_start: dict[str, date] = {}
    latest_finish: dict[str, date] = {}
    for task_id in reversed(order):
        task = tasks[task_id]
        finish = min(
            [plan.deadline, *(latest_start[item] for item in successors[task_id])]
        )
        latest_finish[task_id] = finish
        latest_start[task_id] = finish - timedelta(days=task.duration_days or 0)

    milestones = []
    negative_slack = False
    typical_duration = False
    for task in plan.tasks:
        slack = (latest_start[task.id] - earliest_start[task.id]).days
        negative_slack = negative_slack or slack < 0
        typical_duration = typical_duration or task.provenance == "TYPICAL"
        milestones.append({
            "id": task.id,
            "name": task.name,
            "duration_days": task.duration_days,
            "provenance": task.provenance,
            "earliest_start": earliest_start[task.id].isoformat(),
            "earliest_finish": earliest_finish[task.id].isoformat(),
            "latest_start": latest_start[task.id].isoformat(),
            "latest_finish": latest_finish[task.id].isoformat(),
            "slack_days": slack,
            "status": (
                "infeasible" if slack < 0
                else "at_risk" if slack <= 1 or task.provenance == "TYPICAL"
                else "feasible"
            ),
            "record_type": "task",
            "external_id": task.id,
        })

    terminal_tasks = [task_id for task_id in order if not successors[task_id]]
    terminal = max(terminal_tasks, key=lambda item: longest_path_days[item])
    critical_path = []
    while terminal is not None:
        critical_path.append(terminal)
        terminal = critical_predecessor[terminal]
    critical_path.reverse()

    status = "infeasible" if negative_slack else "at_risk" if typical_duration else "feasible"
    assumptions = [
        f"{task.name} duration is a typical planning assumption."
        for task in plan.tasks if task.provenance == "TYPICAL"
    ]
    return {
        "status": status,
        "milestones": milestones,
        "dependencies": dependencies,
        "critical_path": critical_path,
        "assumptions": assumptions,
    }
