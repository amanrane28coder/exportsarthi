from datetime import date, datetime, timezone
from uuid import uuid4
import pytest
from app.modules.operations.engine import *
from app.modules.operations.models import OperationalRecord, OperationalRecordCreate, SimulateRequest
from app.modules.operations.store import OperationsStore, TYPE_HELPERS, make_type_helper

SID = uuid4()
def rec(eid, rtype="production", days=2, deps=None, start=None, prov="USER_INPUT"):
    now = datetime.now(timezone.utc)
    return OperationalRecord(external_id=eid, record_type=rtype, name=eid, duration_days=days,
        depends_on=deps or [], planned_start=start, provenance=prov, source="test fixture",
        shipment_id=SID, created_at=now, updated_at=now)

def chain():
    return [rec("supplier","supplier",0), rec("material","material",0,["supplier"]),
      rec("bom","bom",0,["material"]), rec("procurement","procurement",3,["bom"],date(2026,1,5)),
      rec("production","production",4,["procurement"]), rec("inspection","inspection",1,["production"]),
      rec("certificate","certificate",1,["inspection"]), rec("packing","packing",1,["certificate"]),
      rec("transport","transport",1,["packing"]), rec("cutoff","cutoff",0,["transport"]),
      rec("vessel","vessel",0,["cutoff"]), rec("port","port_milestone",0,["vessel"])]

def test_all_types_schedule_critical_slack():
    r = calculate_feasibility(chain(), date(2026,1,5), date(2026,1,30))
    assert r["status"] in {"feasible","at_risk"} and "procurement" in r["critical_path"]
    assert calculate_slack(r)["procurement"] is not None
    assert calculate_critical_path(r) == r["critical_path"]
    assert replan_schedule(chain(), date(2026,1,5), date(2026,1,30))["status"] == r["status"]

def test_cycle_and_missing():
    with pytest.raises(OperationsError): validate_graph([rec("a",deps=["b"]), rec("b",deps=["a"])])
    with pytest.raises(OperationsError): validate_graph([rec("a",deps=["missing"])])

def test_zero_unknown_and_working_days():
    assert calculate_feasibility([rec("a",days=0)], date(2026,1,3), date(2026,1,9))["milestones"][0]["earliest_start"] == "2026-01-05"
    unknown = calculate_feasibility([rec("a",days=None,prov="UNVERIFIABLE")], date(2026,1,5), date(2026,1,9))
    assert unknown["status"] == "unverifiable" and unknown["milestones"][0]["slack_days"] is None

def test_negative_slack_parallel():
    records = [rec("a",days=5), rec("b",days=5), rec("c",days=1,deps=["a","b"])]
    r = calculate_feasibility(records, date(2026,1,5), date(2026,1,7))
    assert r["status"] == "infeasible" and min(calculate_slack(r).values()) < 0

def test_procurement_plus4_propagation_confirm_cancel(tmp_path):
    store = OperationsStore(str(tmp_path/"ops.json"))
    for item in chain():
        store.add_record(SID, OperationalRecordCreate(**item.model_dump(exclude={"id","shipment_id","created_at","updated_at"})))
    req = SimulateRequest(record_external_id="procurement", shift_days=4,
        planning_date=date(2026,1,5), deadline=date(2026,1,20))
    sim = store.simulate(SID, req)
    assert "production" in sim["affected_external_ids"] and "cutoff" in sim["affected_external_ids"]
    assert sim["classifications"]["procurement"] == "changed"
    assert sim["after"]["milestones"][4]["earliest_finish"] != sim["before"]["milestones"][4]["earliest_finish"]
    assert store.cancel_simulation(SID, sim["simulation_id"])["status"] == "cancelled"
    sim2 = store.simulate(SID, req)
    report = store.confirm_change_and_refresh(SID, sim2["simulation_id"])
    assert report["affected_external_ids"] and store.list_reports(SID)
    reopened = OperationsStore(str(tmp_path/"ops.json"))
    assert reopened.list_records(SID) and reopened.list_reports(SID)

def test_graph_dependency_trace_and_helpers(tmp_path):
    records = chain(); graph = build_operational_graph(SID, records)
    assert any(n["type"] == "supplier" for n in graph["nodes"])
    assert trace_downstream_impacts(records, "procurement")[0] == "procurement"
    updated = add_dependency(records, "supplier", "production")
    assert "supplier" in next(r for r in updated if r.external_id=="production").depends_on
    store = OperationsStore(str(tmp_path/"ops.json"))
    for name, rtype in TYPE_HELPERS.items():
        helper = make_type_helper(store, rtype)
        made = helper(SID, OperationalRecordCreate(external_id=name, record_type="supplier",
            name=name, duration_days=0, source="test"))
        assert made.record_type == rtype

def test_csv_import(tmp_path):
    store = OperationsStore(str(tmp_path/"ops.json"))
    items = store.import_csv(SID, "external_id,record_type,name,duration_days,depends_on,source\np1,procurement,Buy fabric,3,,supplier email\np2,production,Sew,2,p1,plan\n", "upload.csv")
    assert [i.external_id for i in items] == ["p1","p2"]
