from collections import defaultdict, deque
from copy import deepcopy
from datetime import date, timedelta
from typing import Any
from .models import OperationalRecord

class OperationsError(ValueError): pass

def _working(d: date, holidays: set[date]) -> bool:
    return d.weekday() < 5 and d not in holidays

def roll_forward(d: date, holidays: set[date]) -> date:
    while not _working(d, holidays): d += timedelta(days=1)
    return d

def roll_back(d: date, holidays: set[date]) -> date:
    while not _working(d, holidays): d -= timedelta(days=1)
    return d

def add_working_days(d: date, days: int, holidays: set[date]) -> date:
    d = roll_forward(d, holidays)
    step = 1 if days >= 0 else -1
    for _ in range(abs(days)):
        d += timedelta(days=step)
        while not _working(d, holidays): d += timedelta(days=step)
    return d

def working_days_between(a: date, b: date, holidays: set[date]) -> int:
    if a == b: return 0
    sign = 1 if b > a else -1
    cur, count = a, 0
    while cur != b:
        cur += timedelta(days=sign)
        if _working(cur, holidays): count += sign
    return count

def validate_graph(records: list[OperationalRecord]) -> list[str]:
    ids = [r.external_id for r in records]
    if len(ids) != len(set(ids)): raise OperationsError("Record external_id values must be unique")
    known = set(ids)
    indegree = {i: 0 for i in ids}; succ = defaultdict(list)
    for r in records:
        if r.external_id in r.depends_on: raise OperationsError(f"{r.external_id} cannot depend on itself")
        for dep in r.depends_on:
            if dep not in known: raise OperationsError(f"Unknown prerequisite: {dep}")
            succ[dep].append(r.external_id); indegree[r.external_id] += 1
    ready = deque(i for i in ids if indegree[i] == 0); order = []
    while ready:
        cur = ready.popleft(); order.append(cur)
        for nxt in succ[cur]:
            indegree[nxt] -= 1
            if indegree[nxt] == 0: ready.append(nxt)
    if len(order) != len(ids): raise OperationsError("Dependency graph contains a cycle")
    return order

def calculate_feasibility(records, planning_date: date, deadline: date, holidays: list[date] | None = None) -> dict[str, Any]:
    holidays_set = set(holidays or [])
    order = validate_graph(records)
    by_id = {r.external_id: r for r in records}
    succ = defaultdict(list)
    for r in records:
        for dep in r.depends_on: succ[dep].append(r.external_id)
    unknown = [r for r in records if (r.duration_days is None and r.planned_finish is None and r.due_date is None) or r.provenance == "UNVERIFIABLE"]
    deps = [{"source": d, "target": r.external_id, "kind": "prerequisite"} for r in records for d in r.depends_on]
    if unknown:
        return {"status": "unverifiable", "milestones": [
            {"external_id": r.external_id, "record_type": r.record_type, "name": r.name,
             "duration_days": r.duration_days, "provenance": r.provenance, "source": r.source,
             "earliest_start": None, "earliest_finish": None, "latest_start": None,
             "latest_finish": None, "slack_days": None, "status": "unverifiable"} for r in records],
            "dependencies": deps, "critical_path": [],
            "assumptions": [f"Duration for {r.name} is missing or unverifiable." for r in unknown]}
    duration = {}
    for r in records:
        if r.duration_days is not None: duration[r.external_id] = r.duration_days
        elif r.planned_start and (r.planned_finish or r.due_date):
            duration[r.external_id] = max(0, working_days_between(r.planned_start, r.planned_finish or r.due_date, holidays_set))
        else: duration[r.external_id] = 0
    earliest_start, earliest_finish, longest, crit_pred = {}, {}, {}, {}
    for rid in order:
        r = by_id[rid]
        floors = [planning_date, *(earliest_finish[d] for d in r.depends_on)]
        if r.actual_start: floors.append(r.actual_start)
        elif r.planned_start: floors.append(r.planned_start)
        start = roll_forward(max(floors), holidays_set)
        earliest_start[rid] = start
        finish = r.actual_finish or add_working_days(start, duration[rid], holidays_set)
        earliest_finish[rid] = finish
        pred = max(r.depends_on, key=lambda d: longest[d], default=None)
        crit_pred[rid] = pred
        longest[rid] = (longest[pred] if pred else 0) + duration[rid]
    latest_start, latest_finish = {}, {}
    for rid in reversed(order):
        r = by_id[rid]
        caps = [deadline, *(latest_start[s] for s in succ[rid])]
        if r.due_date: caps.append(r.due_date)
        finish = roll_back(min(caps), holidays_set)
        latest_finish[rid] = finish
        latest_start[rid] = add_working_days(finish, -duration[rid], holidays_set)
    milestones = []
    for r in records:
        slack = working_days_between(earliest_start[r.external_id], latest_start[r.external_id], holidays_set)
        status = "infeasible" if slack < 0 else "at_risk" if slack <= 1 or r.provenance == "TYPICAL" else "feasible"
        milestones.append({"external_id": r.external_id, "record_type": r.record_type, "name": r.name,
            "duration_days": duration[r.external_id], "provenance": r.provenance, "source": r.source,
            "record_status": r.status, "earliest_start": earliest_start[r.external_id].isoformat(),
            "earliest_finish": earliest_finish[r.external_id].isoformat(),
            "latest_start": latest_start[r.external_id].isoformat(),
            "latest_finish": latest_finish[r.external_id].isoformat(),
            "slack_days": slack, "status": status})
    terminals = [i for i in order if not succ[i]] or order
    terminal = max(terminals, key=lambda i: longest[i]) if terminals else None
    critical = []
    while terminal: critical.append(terminal); terminal = crit_pred[terminal]
    critical.reverse()
    status = "infeasible" if any(m["slack_days"] < 0 for m in milestones) else \
             "at_risk" if any(m["status"] == "at_risk" for m in milestones) else "feasible"
    return {"status": status, "milestones": milestones, "dependencies": deps,
            "critical_path": critical,
            "assumptions": [f"{r.name} duration is a typical planning assumption." for r in records if r.provenance == "TYPICAL"]}

def calculate_slack(result: dict) -> dict[str, int | None]:
    return {m["external_id"]: m["slack_days"] for m in result["milestones"]}

def calculate_critical_path(result: dict) -> list[str]:
    return list(result["critical_path"])

def replan_schedule(records, planning_date, deadline, holidays=None):
    return calculate_feasibility(records, planning_date, deadline, holidays)

def build_operational_graph(shipment_id, records, schedule: dict | None = None) -> dict:
    validate_graph(records)
    # Main feasibility milestones key by "id"; operations milestones by "external_id".
    sched = {(m.get("external_id") or m.get("id")): m for m in (schedule or {}).get("milestones", [])}
    nodes = [{"id": f"shipment:{shipment_id}", "type": "shipment", "label": "Shipment",
              "status": (schedule or {}).get("status", "unverifiable"), "metadata": {}}]
    edges = []
    for r in records:
        nid = f"operations:{r.external_id}"
        m = sched.get(r.external_id, {})
        nodes.append({"id": nid, "type": r.record_type, "label": r.name,
                      "status": m.get("status", r.status),
                      "metadata": {**r.model_dump(mode="json"), "schedule": m}})
        edges.append({"id": f"edge:{nid}:shipment", "source": nid,
                      "target": f"shipment:{shipment_id}", "relationship": "contributes_to"})
        for dep in r.depends_on:
            edges.append({"id": f"edge:{dep}:{r.external_id}", "source": f"operations:{dep}",
                          "target": nid, "relationship": "prerequisite"})
    return {"nodes": nodes, "edges": edges}

def add_dependency(records, source_external_id: str, target_external_id: str):
    updated = deepcopy(records)
    target = next((r for r in updated if r.external_id == target_external_id), None)
    if target is None or not any(r.external_id == source_external_id for r in updated):
        raise OperationsError("Dependency record not found")
    if source_external_id not in target.depends_on: target.depends_on.append(source_external_id)
    validate_graph(updated)
    return updated

def trace_downstream_impacts(records, changed_external_id: str) -> list[str]:
    validate_graph(records)
    succ = defaultdict(list)
    for r in records:
        for dep in r.depends_on: succ[dep].append(r.external_id)
    if changed_external_id not in {r.external_id for r in records}:
        raise OperationsError("Changed record not found")
    ordered, seen, queue = [changed_external_id], {changed_external_id}, deque([changed_external_id])
    while queue:
        cur = queue.popleft()
        for nxt in succ[cur]:
            if nxt not in seen: seen.add(nxt); ordered.append(nxt); queue.append(nxt)
    return ordered

def simulate_change(records, record_external_id: str, shift_days: int,
                    planning_date: date, deadline: date, holidays=None) -> dict:
    before = calculate_feasibility(records, planning_date, deadline, holidays)
    changed = deepcopy(records)
    target = next((r for r in changed if r.external_id == record_external_id), None)
    if target is None: raise OperationsError("Changed record not found")
    delta = timedelta(days=shift_days)
    if target.planned_start: target.planned_start += delta
    if target.planned_finish: target.planned_finish += delta
    if target.due_date and target.record_type in {"procurement", "cutoff", "port_milestone", "vessel"}:
        target.due_date += delta
    if not target.planned_start and not target.planned_finish:
        target.planned_start = planning_date + delta
    after = calculate_feasibility(changed, planning_date, deadline, holidays)
    affected = trace_downstream_impacts(records, record_external_id)
    before_m = {m["external_id"]: m for m in before["milestones"]}
    classifications = {}
    for m in after["milestones"]:
        rid = m["external_id"]; b = before_m[rid]
        if rid == record_external_id: classifications[rid] = "changed"
        elif m["status"] == "unverifiable": classifications[rid] = "unverifiable"
        elif m["status"] == "infeasible" and b["status"] != "infeasible": classifications[rid] = "infeasible"
        elif rid in affected and (m["slack_days"] != b["slack_days"] or m["earliest_finish"] != b["earliest_finish"]):
            classifications[rid] = "at_risk"
        else: classifications[rid] = "unchanged"
    return {"record_external_id": record_external_id, "shift_days": shift_days,
            "before": before, "after": after, "affected_external_ids": affected,
            "classifications": classifications, "changed_records": changed}

def recalculate_schedule(records, planning_date, deadline, holidays=None):
    return calculate_feasibility(records, planning_date, deadline, holidays)

def generate_impact_report(simulation: dict) -> dict:
    return {k: v for k, v in simulation.items() if k != "changed_records"}
