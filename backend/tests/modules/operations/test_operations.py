from datetime import date, datetime, timezone
from uuid import uuid4
import pytest
from app.modules.operations.engine import *
from app.modules.operations.models import OperationalEventCreate, OperationalRecord, OperationalRecordCreate, SimulateRequest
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

def test_live_event_confirm_propagates_and_reject_no_change(tmp_path):
    from app.modules.operations.models import OperationalEventCreate
    store = OperationsStore(str(tmp_path/"ops.json"))
    for item in chain():
        store.add_record(SID, OperationalRecordCreate(**item.model_dump(exclude={"id","shipment_id","created_at","updated_at"})))
    before = next(r for r in store.list_records(SID) if r.external_id=="procurement").planned_start
    ev = store.create_event(SID, OperationalEventCreate(record_external_id="procurement",
        event_type="supplier_delay", shift_days=4, source="supplier email (simulated)",
        evidence="Fabric dispatch delayed by 4 days", planning_date=date(2026,1,5), deadline=date(2026,1,20)))
    assert ev.status=="PENDING" and store.list_events(SID,"PENDING")
    # pending does not change records
    assert next(r for r in store.list_records(SID) if r.external_id=="procurement").planned_start==before
    result = store.confirm_event(SID, ev.id)
    assert result["event"]["status"]=="CONFIRMED"
    assert "production" in result["impact_report"]["affected_external_ids"]
    assert "cutoff" in result["impact_report"]["affected_external_ids"]
    after = next(r for r in store.list_records(SID) if r.external_id=="procurement").planned_start
    assert (after-before).days==4
    with pytest.raises(OperationsError): store.confirm_event(SID, ev.id)
    ev2 = store.create_event(SID, OperationalEventCreate(record_external_id="production",
        event_type="note", new_values={"name":"Sewing"}, source="user"))
    assert store.reject_event(SID, ev2.id).status=="REJECTED"
    assert next(r for r in store.list_records(SID) if r.external_id=="production").name=="production"
    reopened = OperationsStore(str(tmp_path/"ops.json"))
    assert len(reopened.list_events(SID))==2 and reopened.list_reports(SID)

def test_event_rejects_identity_changes_and_invalid_record_values(tmp_path):
    from pydantic import ValidationError

    store = OperationsStore(str(tmp_path/"ops.json"))
    store.add_record(SID, OperationalRecordCreate(
        external_id="procurement",
        record_type="procurement",
        name="Buy fabric",
        duration_days=3,
        source="test",
    ))
    with pytest.raises(ValidationError, match="unsupported record field"):
        OperationalEventCreate(
            record_external_id="procurement",
            event_type="supplier_update",
            new_values={"external_id": "replacement"},
            source="supplier email",
        )
    invalid_date = OperationalEventCreate(
        record_external_id="procurement",
        event_type="supplier_update",
        new_values={"planned_start": "not-a-date"},
        source="supplier email",
    )
    with pytest.raises(OperationsError, match="Invalid event values"):
        store.create_event(SID, invalid_date)

def test_csv_preview_no_write_and_atomic_import(tmp_path):
    store = OperationsStore(str(tmp_path/"ops.json"))
    csv_text="external_id,record_type,name,duration_days,depends_on,source\np1,procurement,Buy fabric,3,,supplier email\np2,production,Sew,2,p1,plan\n"
    preview = store.preview_csv(SID, csv_text, "upload.csv")
    assert preview["valid"] and preview["create_count"]==2 and store.list_records(SID)==[]
    dup = store.preview_csv(SID, csv_text+"p1,procurement,Dup,1,,x\n", "upload.csv")
    assert not dup["valid"]
    with pytest.raises(OperationsError): store.import_csv(SID, csv_text+"p1,procurement,Dup,1,,x\n", "upload.csv")
    assert store.list_records(SID)==[]
    assert [i.external_id for i in store.import_csv(SID, csv_text, "upload.csv")]==["p1","p2"]

def test_csv_normalizes_bom_headers_and_rejects_invalid_dependencies_atomically(tmp_path):
    store = OperationsStore(str(tmp_path/"ops.json"))
    valid = "\ufeff External_ID , RECORD_TYPE , Name , Duration_Days , Depends_On , Source\np1,procurement,Buy fabric,3,,supplier email\np2,production,Sew,2,p1,plan\n"
    assert store.preview_csv(SID, valid, "upload.csv")["valid"]
    assert [item.external_id for item in store.import_csv(SID, valid, "upload.csv")] == ["p1", "p2"]

    invalid = "external_id,record_type,name,duration_days,depends_on\np3,production,Sew,2,missing\n"
    preview = store.preview_csv(SID, invalid, "upload.csv")
    assert not preview["valid"]
    assert "Unknown prerequisite" in preview["errors"][0]["error"]
    with pytest.raises(OperationsError):
        store.import_csv(SID, invalid, "upload.csv")
    assert [record.external_id for record in store.list_records(SID)] == ["p1", "p2"]
    malformed = store.preview_csv(
        SID,
        'external_id,record_type,name\n"unterminated,production,Sew',
        "upload.csv",
    )
    assert not malformed["valid"]
    assert "Malformed CSV" in malformed["errors"][0]["error"]

@pytest.mark.parametrize(
    "csv_text",
    [
        "\n\nID;Type;Name;Duration Days\np1;procurement;Buy fabric;3\n",
        "sep=;\n\nID;Type;Name;Duration Days\np1;procurement;Buy fabric;3\n",
    ],
)
def test_csv_recognizes_first_nonempty_header_row_and_common_aliases(tmp_path, csv_text):
    store = OperationsStore(str(tmp_path / "ops.json"))

    preview = store.preview_csv(SID, csv_text, "upload.csv")

    assert preview["valid"]
    assert preview["create_count"] == 1
    records = store.import_csv(SID, csv_text, "upload.csv")
    assert [(item.external_id, item.record_type, item.name, item.duration_days) for item in records] == [
        ("p1", "procurement", "Buy fabric", 3)
    ]

def test_csv_import_rolls_back_memory_when_persistence_fails(tmp_path, monkeypatch):
    store = OperationsStore(str(tmp_path/"ops.json"))
    csv_text = "external_id,record_type,name,duration_days,depends_on,source\np1,procurement,Buy fabric,3,,supplier email\n"

    def fail_save():
        raise OSError("simulated disk failure")

    monkeypatch.setattr(store, "_save", fail_save)
    with pytest.raises(OSError, match="simulated disk failure"):
        store.import_csv(SID, csv_text, "upload.csv")
    assert store.list_records(SID) == []

SAMPLE_EML = b"""From: Supplier Ops <ops@supplier.example>
To: exports@buyer.example
Subject: Fabric dispatch update (simulated sample)
Date: Sat, 12 Dec 2026 18:30:00 +0530
Content-Type: text/plain; charset=utf-8

Hello team,
Fabric dispatch is delayed by 4 days due to dyeing backlog.
We will confirm the revised dispatch shortly.
Regards, Supplier Ops (simulated sample, not a real supplier)
"""

def test_email_auto_extract_pending_then_confirm(tmp_path):
    from app.modules.operations.email_ingest import extract_event, parse_email
    store = OperationsStore(str(tmp_path/"ops.json"))
    for item in chain():
        store.add_record(SID, OperationalRecordCreate(**item.model_dump(exclude={"id","shipment_id","created_at","updated_at"})))
    parsed = parse_email(SAMPLE_EML, "supplier-delay.eml")
    assert "ops@supplier.example" in parsed["sender"] and parsed["source_timestamp"] is not None
    out = extract_event(SAMPLE_EML, "supplier-delay.eml", store.list_records(SID),
                        planning_date=date(2026,1,5), deadline=date(2026,1,20))
    payload = out["payload"]
    assert payload.record_external_id == "procurement" and payload.shift_days == 4
    assert "delayed by 4 days" in payload.evidence and payload.provenance == "UNVERIFIABLE"
    ev = store.create_event(SID, payload)
    assert ev.status == "PENDING"
    result = store.confirm_event(SID, ev.id)
    assert "production" in result["impact_report"]["affected_external_ids"]

def test_email_revised_date_and_needs_review(tmp_path):
    from app.modules.operations.email_ingest import extract_event
    store = OperationsStore(str(tmp_path/"ops.json"))
    for item in chain():
        store.add_record(SID, OperationalRecordCreate(**item.model_dump(exclude={"id","shipment_id","created_at","updated_at"})))
    txt = b"From: a@b.example\nSubject: update\n\nProcurement dispatch revised to 9 January 2026.\n"
    out = extract_event(txt, "update.txt", store.list_records(SID))
    assert out["payload"].shift_days is None
    assert out["payload"].new_values == {"planned_start": "2026-01-09"}
    event = store.create_event(SID, out["payload"])
    store.confirm_event(SID, event.id)
    procurement = next(r for r in store.list_records(SID) if r.external_id == "procurement")
    assert procurement.planned_start == date(2026, 1, 9)
    with pytest.raises(OperationsError):
        extract_event(b"Hello, all good here.", "x.txt", store.list_records(SID))

def test_event_confirmation_rolls_back_when_persistence_fails(tmp_path, monkeypatch):
    store = OperationsStore(str(tmp_path/"ops.json"))
    record = OperationalRecordCreate(
        external_id="procurement",
        record_type="procurement",
        name="Buy fabric",
        duration_days=3,
        planned_start=date(2026, 1, 5),
        source="test",
    )
    store.add_record(SID, record)
    event = store.create_event(SID, OperationalEventCreate(
        record_external_id="procurement",
        event_type="supplier_delay",
        shift_days=4,
        source="supplier email",
    ))

    def fail_save():
        raise OSError("simulated disk failure")

    monkeypatch.setattr(store, "_save", fail_save)
    with pytest.raises(OSError, match="simulated disk failure"):
        store.confirm_event(SID, event.id)
    assert next(r for r in store.list_records(SID) if r.external_id == "procurement").planned_start == date(2026, 1, 5)
    assert store.list_events(SID)[0].status == "PENDING"
