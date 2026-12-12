#!/usr/bin/env python3
"""Seed the S.S. Mills published court case as a demo shipment via the API.

PUBLISHED COURT CASE - NOT A CUSTOMER. Facts are taken from the public
consumer-court judgment record (see docs/cases/ss-mills-published-case.md):
  https://www.consumercourt.in/judgment/ms.-s.s.-mills3-ors._vs_chairman-jammukashmir-bank-ltd.anr.

Fields absent from the source (HS code, port, vessel, packing, destination
country, incoterm) are left blank / UNVERIFIABLE, never invented.

Idempotent-ish / resume-safe: if a shipment with reference
SS-MILLS-PUBLISHED-CASE already exists, the script reuses it and completes
only the missing stages (documents, obligations, records, event, report,
exposure), without creating duplicates. Seed against a DEMO_MODE backend
only; do not
restart the backend afterwards (in-memory seed data would be wiped).

Usage:
  python3 scripts/seed_ss_mills_case.py
  EXPORTSARTHI_API_BASE=http://127.0.0.1:8000/api/v1 python3 scripts/seed_ss_mills_case.py
"""
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE = os.environ.get("EXPORTSARTHI_API_BASE", "http://127.0.0.1:8000/api/v1")
REFERENCE = "SS-MILLS-PUBLISHED-CASE"
SOURCE_URL = (
    "https://www.consumercourt.in/judgment/"
    "ms.-s.s.-mills3-ors._vs_chairman-jammukashmir-bank-ltd.anr."
)
LABEL = "published court case, not a customer"


def call(method, path, body=None, raw=None, ctype="application/json"):
    data = raw if raw is not None else (
        json.dumps(body).encode() if body is not None else None
    )
    req = urllib.request.Request(
        BASE + path, data=data, method=method, headers={"Content-Type": ctype}
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            txt = r.read().decode()
            return r.status, (json.loads(txt) if txt else {})
    except urllib.error.HTTPError as e:
        txt = e.read().decode()
        try:
            return e.code, json.loads(txt)
        except Exception:
            return e.code, {"raw": txt[:500]}


def upload(path, fields, filename, content, ctype="text/plain"):
    b = "----ssmills" + uuid.uuid4().hex
    parts = []
    for k, v in fields.items():
        parts.append(
            f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        )
    parts.append(
        f'--{b}\r\nContent-Disposition: form-data; name="file"; '
        f'filename="{filename}"\r\nContent-Type: {ctype}\r\n\r\n'.encode()
        + content.encode()
        + b"\r\n"
    )
    parts.append(f"--{b}--\r\n".encode())
    return call("POST", path, raw=b"".join(parts),
                ctype=f"multipart/form-data; boundary={b}")


def log(label, status, obj, extra=""):
    print(f"{label}: HTTP {status} {extra}", flush=True)
    if status >= 400:
        print("  ERR", json.dumps(obj)[:600], flush=True)


def count_of(obj):
    if isinstance(obj, dict) and "shipment" in obj and "workspace" not in obj:
        return sum(len(obj.get(k, [])) for k in
                   ("documents", "obligations", "exposures", "amendments")
                   if isinstance(obj.get(k), list))
    if isinstance(obj, dict):
        for key in ("items", "obligations", "documents", "exposures",
                    "amendments", "milestones", "nodes", "edges", "records",
                    "events", "reports"):
            if isinstance(obj.get(key), list):
                return len(obj[key])
        return len(obj)
    if isinstance(obj, list):
        return len(obj)
    return 0


def verify_panels(sid):
    """Read-only panel checks; returns dict of endpoint -> (status, count)."""
    panels = [
        ("obligations", f"/shipments/{sid}/obligations"),
        ("amendments", f"/shipments/{sid}/amendments"),
        ("feasibility", f"/shipments/{sid}/feasibility"),
        ("exposures", f"/shipments/{sid}/exposures"),
        ("impact-graph", f"/shipments/{sid}/impact-graph"),
        ("operations/records", f"/shipments/{sid}/operations/records"),
        ("operations/events", f"/shipments/{sid}/operations/events"),
        ("operations/graph", f"/shipments/{sid}/operations/graph"),
        ("operations/reports", f"/shipments/{sid}/operations/reports"),
        ("workspace", f"/shipments/{sid}/workspace"),
    ]
    results = {}
    for name, path in panels:
        s, r = call("GET", path)
        results[name] = (s, count_of(r))
        log(f"panel {name}", s, r, f"count={count_of(r)}")
    s, r = call("POST", f"/shipments/{sid}/evaluate",
                {"evaluation_date": "2004-04-24", "event_type": "shipment",
                 "reason": f"S.S. Mills {LABEL}: evaluation at document-forwarding date"})
    results["evaluate"] = (s, count_of(r))
    log("panel evaluate", s, r,
        f"verdict={r.get('verdict')} blockers={len(r.get('blockers', []))} "
        f"warnings={len(r.get('warnings', []))} "
        f"unverifiable={len(r.get('unverifiable_items', []))} "
        f"summary={r.get('exposure_summary')}")
    return results, r


def extract_doc(sid, doc_id, name):
    """Vachan extract, falling back to the main documents extract.

    The in-memory Vachan repository is rebuilt per request
    (adapt_repository), so its processing records do not survive between
    the upload and extract calls and Vachan extract returns 404
    "Document processing record ... was not found" in DEMO_MODE. The main
    extract endpoint reads the same stored document from the shared
    repository and persists the same obligation proposals.
    """
    s, r = call("POST", f"/shipments/{sid}/vachan/documents/{doc_id}/extract", {})
    log(f"vachan extract {name}", s, r,
        f"status={r.get('status')} facts={len(r.get('facts', []))} "
        f"obligations={len(r.get('candidate_obligations', []))} "
        f"warnings={r.get('warnings')}")
    if s == 404:
        s, r = call("POST", f"/shipments/{sid}/documents/{doc_id}/extract", {})
        log(f"main extract fallback {name}", s, r,
            f"status={r.get('status')} facts={len(r.get('facts', []))} "
            f"obligations={len(r.get('candidate_obligations', []))} "
            f"warnings={r.get('warnings')}")
    for o in r.get("candidate_obligations", []):
        print("   obl", o["obligation_type"], "|", o["requirement"][:130])
    for f in r.get("facts", []):
        print("   fact", f.get("field_name"), f.get("proposed_value"))
    return s, r


# Case summary document. Obligation-bearing sentences use the extractor's
# trigger words (quantity / delivery) and avoid decimal penalty clauses.
# Abbreviations with periods are avoided in obligation sentences so quoted
# text is not fragmented. Every figure is from the published case; the
# per-piece price is labelled derived.
CASE_SUMMARY = f"""PUBLISHED COURT CASE SUMMARY - NOT A CUSTOMER ORDER.
Source: {SOURCE_URL}
Exporter: SS Mills, Tirupur, a knitted garment manufacturer and exporter (published court case, not a customer).
Buyer: Lynx Trading Company Limited, acting through agent Sheriff and Sons (published court case, not a customer).
Product: blue cotton basic T-shirts.
Quantity: 21,000 blue cotton basic T-shirts for a total consideration of Rs 11,34,000.
Unit price: Rs 54 per piece (derived from the published total and quantity).
Advance received: Rs 3,00,000 already received before the balance fell due.
Balance: Rs 8,34,000 covered by a letter of credit dated 23 March 2004.
Delivery of the goods to the agent of the buyer, Sheriff and Sons, was required under the supply order.
Delivery was completed and the letter of credit balance of Rs 8,34,000 depended on documents submitted for negotiation.
HS code, port, vessel and carton details are not in the source and remain UNVERIFIABLE.
Destination country and incoterm are not in the source and remain UNVERIFIABLE.
"""

# Timeline / outcome document (no obligation trigger words by design).
CASE_TIMELINE = f"""PUBLISHED COURT CASE TIMELINE - NOT A CUSTOMER RECORD.
Source: {SOURCE_URL}
23 March 2004: letter of credit issued for Rs 8,34,000.
25 March 2004: goods handed to the agent of the buyer.
26 March 2004: goods accepted and documents submitted for negotiation.
24 April 2004: documents forwarded to the issuing bank, 29 days after submission.
After presentation the bank refused to honour the letter of credit of Rs 8,34,000.
30 July 2013: State Commission directed payment of Rs 8,34,000.
29 November 2022: appeal record in the consumer court.
Advance secured was Rs 3,00,000 of the Rs 11,34,000 order value.
The letter of credit amount refused was Rs 8,34,000 of the order value.
"""


def main():
    # Idempotency: reuse an existing shipment with this reference.
    s, r = call("GET", f"/shipments?search={REFERENCE}&limit=100")
    log("search existing shipment", s, r, f"count={count_of(r)}")
    existing = [i for i in r.get("items", [])
                if i.get("shipment_reference") == REFERENCE]
    sid = None
    if existing:
        sid = existing[0]["id"]
        print(f"EXISTING_SHIPMENT_REUSED id={sid} reference={REFERENCE} "
              "(resuming missing stages only)")

    # 1. Shipment. Case dates are used as-is (2004); unknowns stay null.
    if sid is None:
        s, ship = call("POST", "/shipments", {
            "shipment_reference": REFERENCE,
            "buyer_name": "M/s Lynx Trading Co. Ltd via agent M/s Sheriff and Sons "
                          "(published court case, not a customer)",
            "seller_name": "M/s S.S. Mills, Tirupur "
                           "(published court case, not a customer)",
            "product_description": "Blue cotton basic T-shirts "
                                   "(published court case, not a customer)",
            "hs_code": None,
            "destination_country": "UNVERIFIABLE (not in published case source)",
            "port_of_loading": None,
            "incoterm": None,
            "currency": "INR",
            "quantity": "21000",
            "quantity_unit": "pcs",
            "contract_value": "1134000",
            "expected_delivery_date": "2004-03-25",
            "latest_shipment_date": None,
            "payment_terms": "Advance Rs 3,00,000 received; balance Rs 8,34,000 "
                             "by letter of credit dated 23 Mar 2004 "
                             "(published court case, not a customer)",
            "has_iec": None, "has_ad_code": None, "has_gst_lut": None,
            "igst_paid": None, "has_rcmc": None, "msme": None,
            "imported_inputs": None, "transport_mode": None,
        })
        log("create shipment", s, ship)
        assert s == 201, ship
        sid = ship["id"]
        print("SHIPMENT_ID", sid)

    # 2. Upload + extract case documents via Vachan.
    s, r = call("GET", f"/shipments/{sid}/vachan/documents")
    existing_docs = {}
    if s == 200 and isinstance(r, list):
        for item in r:
            doc = item.get("document") or {}
            if doc.get("filename"):
                existing_docs[doc["filename"]] = doc.get("id")
    docs = {}
    for name, dtype, fn, content, sender in [
        ("summary", "purchase_order", "SS-MILLS-published-case-summary.txt",
         CASE_SUMMARY, "Published court case record (not a customer)"),
        ("timeline", "other", "SS-MILLS-published-case-timeline.txt",
         CASE_TIMELINE, "Published court case record (not a customer)"),
    ]:
        if fn in existing_docs:
            docs[name] = existing_docs[fn]
            print(f" doc {name} reused {docs[name]}")
        else:
            s, r = upload(f"/shipments/{sid}/vachan/documents",
                          {"document_type": dtype, "sender": sender}, fn, content)
            log(f"vachan upload {name}", s, r)
            assert s in (200, 201), r
            docs[name] = (r.get("document") or {}).get("id")
            print(" doc", name, docs[name], "duplicate", r.get("duplicate"))
        extract_doc(sid, docs[name], name)

    # 3. Confirm obligations proposed from the case summary document.
    s, r = call("GET", f"/shipments/{sid}/obligations")
    log("list obligations", s, r, f"count={len(r.get('items', []))}")
    confirmed = []
    for o in r.get("items", []):
        if (o["source"]["document_id"] == docs["summary"]
                and o["confirmation_status"] == "proposed"):
            s2, r2 = call(
                "PATCH",
                f"/shipments/{sid}/obligations/{o['id']}/decision",
                {"decision": "confirm",
                 "reviewer_note": f"S.S. Mills {LABEL}: confirmed from "
                                  f"published case summary, source {SOURCE_URL}"})
            log(f"confirm {o['obligation_type']}", s2, r2)
            if s2 == 200:
                confirmed.append(o)
    s, r = call("GET", f"/shipments/{sid}/obligations")
    confirmed = [o for o in r.get("items", [])
                 if o["confirmation_status"] == "confirmed"]
    print("CONFIRMED_OBLIGATIONS", len(confirmed),
          [o["obligation_type"] for o in confirmed])

    # Fulfilment review: goods were accepted (timeline document evidence).
    delivery_obl = [o for o in confirmed
                    if o["requirement"].startswith("Delivery of the goods")]
    if delivery_obl:
        s, r = call(
            "POST",
            f"/shipments/{sid}/obligations/{delivery_obl[0]['id']}/fulfilment-review",
            {"status": "satisfied", "evidence_document_id": docs["timeline"],
             "quoted_text": "26 March 2004: goods accepted and documents "
                            "submitted for negotiation.",
             "reviewer_note": f"S.S. Mills {LABEL}: acceptance recorded in "
                              "published case timeline"})
        log("fulfilment review delivery", s, r, json.dumps(r)[:250])

    # 4. Operations records: published-case timeline as a dependency chain.
    src = f"Published court case record ({LABEL}): {SOURCE_URL}"
    recs = [
        ("ss-lc-issued", "certificate",
         "Letter of credit issued Rs 8,34,000 (published case)",
         0, [], "2004-03-23", "2004-03-23"),
        ("ss-delivery-to-agent", "transport",
         "Goods handed to agent of buyer (published case)",
         2, ["ss-lc-issued"], "2004-03-23", "2004-03-25"),
        ("ss-acceptance", "inspection",
         "Goods accepted (published case)",
         1, ["ss-delivery-to-agent"], "2004-03-25", "2004-03-26"),
        ("ss-documents-submitted", "certificate",
         "Documents submitted for negotiation (published case)",
         0, ["ss-acceptance"], "2004-03-26", "2004-03-26"),
        ("ss-documents-forwarded", "transport",
         "Documents forwarded to issuing bank, 29-day gap (published case)",
         29, ["ss-documents-submitted"], "2004-03-26", "2004-04-24"),
        ("ss-lc-refusal", "shipment",
         "Bank refused to honour letter of credit Rs 8,34,000 "
         "(published case, refusal date not in source)",
         0, ["ss-documents-forwarded"], None, None),
    ]
    s, r = call("GET", f"/shipments/{sid}/operations/records")
    existing_recs = {i.get("external_id") for i in r.get("items", [])}
    for ext, typ, name, dur, deps, ps, pf in recs:
        if ext in existing_recs:
            print(f"record {ext}: already exists, skipped")
            continue
        body = {"external_id": ext, "record_type": typ, "name": name,
                "duration_days": dur, "depends_on": deps,
                "status": "actual", "provenance": "VERIFIED", "source": src,
                "metadata": {"published_case": True, "not_a_customer": True,
                             "source_url": SOURCE_URL}}
        if ps:
            body["planned_start"] = ps
            body["actual_start"] = ps
        if pf:
            body["planned_finish"] = pf
            body["actual_finish"] = pf
            body["due_date"] = pf
        s, r = call("POST", f"/shipments/{sid}/operations/records", body)
        log(f"record {ext}", s, r)

    # Pending operations event: the 29-day forwarding gap (left PENDING for
    # the demo walkthrough, like the Al Noor delay email).
    s, r = call("GET", f"/shipments/{sid}/operations/events")
    if r.get("items"):
        print(f"operations events already exist ({len(r['items'])}), skipped")
        s = None
    if s is not None:
        s, r = call("POST", f"/shipments/{sid}/operations/events", {
            "record_external_id": "ss-documents-forwarded",
            "event_type": "documents_forwarded_late",
            "shift_days": 29,
            "source": src,
            "provenance": "VERIFIED",
            "evidence": "24 April 2004: documents forwarded to the issuing bank, "
                        "29 days after submission.",
            "planning_date": "2004-03-23",
            "deadline": "2004-04-24",
        })
        log("operations event 29-day gap (PENDING)", s, r, json.dumps(r)[:300])

    # Simulate 0-day + confirm -> impact report (records unchanged).
    s, r = call("GET", f"/shipments/{sid}/operations/reports")
    if r.get("items"):
        print(f"operations reports already exist ({len(r['items'])}), "
              "simulation skipped")
        s = None
    if s is not None:
        s, r = call("POST", f"/shipments/{sid}/operations/simulate",
                    {"planning_date": "2004-03-23", "deadline": "2004-04-24",
                     "record_external_id": "ss-documents-forwarded",
                     "shift_days": 0})
        log("simulate 0-day forwarding", s, r, json.dumps(r)[:300])
        if s == 200 and r.get("simulation_id"):
            s2, r2 = call(
                "POST",
                f"/shipments/{sid}/operations/simulate/{r['simulation_id']}/confirm",
                {})
            log("confirm simulation (report)", s2, r2, json.dumps(r2)[:300])

    # Ops feasibility calculate (before main PUT: calculate overwrites the
    # stored feasibility, so the main plan is written last, as in Al Noor).
    s, r = call("POST", f"/shipments/{sid}/operations/feasibility/calculate",
                {"planning_date": "2004-03-23", "deadline": "2004-04-24",
                 "holidays": []})
    log("ops feasibility calculate", s, r,
        f"status={r.get('status')} critical={r.get('critical_path')} "
        f"milestones={len(r.get('milestones', []))}")

    # 5. Main feasibility plan mirroring the timeline chain.
    tasks = [{"id": e, "name": n, "duration_days": d,
              "provenance": "VERIFIED", "depends_on": deps}
             for e, t, n, d, deps, ps, pf in recs]
    s, r = call("PUT", f"/shipments/{sid}/feasibility",
                {"planning_date": "2004-03-23", "deadline": "2004-04-24",
                 "tasks": tasks})
    log("PUT feasibility plan", s, r,
        f"status={r.get('status')} milestones={len(r.get('milestones', []))} "
        f"critical={r.get('critical_path')}")

    # 6. Money exposure: LC amount refused, Rs 8,34,000, as a documentary
    # fixed-amount exposure on the confirmed LC obligation. This is the
    # published-case amount at risk, not a penalty clause.
    s, r = call("GET", f"/shipments/{sid}/obligations")
    lc_obl = [o for o in r.get("items", [])
              if o["confirmation_status"] == "confirmed"
              and "8,34,000" in o["requirement"]
              and "letter of credit" in o["requirement"].lower()]
    s, r = call("GET", f"/shipments/{sid}/exposures")
    if any(str(i.get("amount")) in ("834000", "834000.00")
           for i in r.get("items", [])):
        print("LC exposure Rs 8,34,000 already exists, skipped")
    elif lc_obl:
        s, r = call("POST", f"/shipments/{sid}/exposures", {
            "obligation_id": lc_obl[0]["id"],
            "delay_days": 29,
            "terms": {
                "penalty_type": "documentary",
                "currency": "INR",
                "fixed_amount": "834000",
                "grace_period_days": 0,
                "reviewer_id": "ss-mills-case-seed (published court case)",
                "reviewer_note": "LC amount refused in published court case "
                                 "(not a penalty clause, not a customer): "
                                 "Rs 8,34,000 at risk after documents were "
                                 f"forwarded 29 days after submission. {SOURCE_URL}",
            },
            "interaction": "single",
            "additional_clauses": [],
        })
        log("LC exposure Rs 8,34,000", s, r, json.dumps(r)[:400])
    else:
        print("WARNING: no confirmed LC obligation found; exposure skipped")

    # 7. Evaluate + Tithi replay on case dates.
    s, r = call("POST", f"/shipments/{sid}/evaluate",
                {"evaluation_date": "2004-04-24", "event_type": "shipment",
                 "reason": f"S.S. Mills {LABEL}: evaluation at "
                           "document-forwarding date"})
    log("evaluate", s, r,
        f"verdict={r.get('verdict')} blockers={len(r.get('blockers', []))} "
        f"warnings={len(r.get('warnings', []))} "
        f"unverifiable={len(r.get('unverifiable_items', []))} "
        f"summary={r.get('exposure_summary')}")
    s, r = call("POST", f"/shipments/{sid}/tithi/replay",
                {"event_date_from": "2004-03-01",
                 "event_date_to": "2004-04-30", "event_type": "shipment"})
    log("tithi replay", s, r,
        json.dumps({k: (len(v) if isinstance(v, list) else v)
                    for k, v in r.items()
                    if k not in ("evaluation_before",
                                 "evaluation_after")})[:500])

    # 8. Panel verification (read-only; evaluate re-run is idempotent).
    print("--- PANEL VERIFICATION ---")
    verify_panels(sid)
    print(f"SEEDED id={sid} reference={REFERENCE} "
          f"confirmed_obligations={len(confirmed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
