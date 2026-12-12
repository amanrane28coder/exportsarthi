#!/usr/bin/env python3
"""Seed the GeM tender (Case 2) as a demo shipment via the API.

PUBLIC TENDER - NOT A CUSTOMER, NOT AN EXPORT. Facts are taken from the
public GeM tender record (see docs/cases/gem-tender-case.md):
  https://bidplus.gem.gov.in/showbidDocument/8902740
  Bid GEM/2026/B/7165991 dated 30-01-2026
  Buyer/consignee: Army Recruiting Office Gwalior (Department of Military
  Affairs, Indian Army, Ministry of Defence per tender)
  5,000 cotton T-shirts, 15-day delivery, estimated bid value Rs 9,98,000.

Fields absent from the facts used here (HS code, port, incoterm, seller
identity, award status, detailed specification, penalty terms, delivery
start trigger) are left blank / UNVERIFIABLE, never invented. Money
exposure is an honest abstain: an unpriced_risk record with no amount,
because no penalty clause is verified from the source. The estimated bid
value is noted as an estimate only, never as a penalty base.

The 15-day feasibility chain uses TYPICAL planning-assumption durations
summing to exactly 15 days (zero slack), anchored at the bid date
2026-01-30 for demo arithmetic only; the tender delivery start trigger
is UNVERIFIABLE from the facts used here.

Idempotent-ish / resume-safe: if a shipment with reference
GEM-TENDER-CASE-2 already exists, the script reuses it and completes
only the missing stages, without creating duplicates. Seed against a
DEMO_MODE backend only; do not restart the backend afterwards
(in-memory seed data would be wiped).

Usage:
  python3 scripts/seed_gem_tender_case.py
  EXPORTSARTHI_API_BASE=http://127.0.0.1:8000/api/v1 python3 scripts/seed_gem_tender_case.py
"""
import json
import os
import sys
import urllib.error
import urllib.request
import uuid

BASE = os.environ.get("EXPORTSARTHI_API_BASE", "http://127.0.0.1:8000/api/v1")
REFERENCE = "GEM-TENDER-CASE-2"
SOURCE_URL = "https://bidplus.gem.gov.in/showbidDocument/8902740"
BID_ID = "GEM/2026/B/7165991"
LABEL = "public tender, not a customer/export"
PLANNING_DATE = "2026-01-30"   # bid date, demo anchor only (see docstring)
DEADLINE = "2026-02-14"        # PLANNING_DATE + 15 days, demo arithmetic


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
    b = "----gemtender" + uuid.uuid4().hex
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
                {"evaluation_date": PLANNING_DATE, "event_type": "shipment",
                 "reason": f"GeM tender Case 2 ({LABEL}): evaluation at "
                           "bid-date planning anchor"})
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


# Tender summary document. Obligation-bearing sentences use the extractor's
# trigger words (quantity / delivery); every other sentence avoids them.
# Abbreviations with periods are avoided in obligation sentences so quoted
# text is not fragmented. Every figure is from the public tender facts.
TENDER_SUMMARY = f"""PUBLIC TENDER SUMMARY - NOT A CUSTOMER ORDER AND NOT AN EXPORT.
Source: {SOURCE_URL}
Bid {BID_ID} dated 30-01-2026 on the Government e-Marketplace (public tender, not a customer/export).
Buyer and consignee: Army Recruiting Office Gwalior, Department of Military Affairs, Indian Army, Ministry of Defence per tender (public tender, not a customer/export).
Quantity: 5,000 cotton T-shirts are required under the public tender (public tender, not a customer/export).
Delivery period is 15 days to Army Recruiting Office Gwalior (public tender, not a customer/export).
Specification check quantity: cotton T-shirts must match the tender specification before handover at Gwalior and detailed specification detail is UNVERIFIABLE from the facts used here (public tender, not a customer/export).
Estimated bid value is Rs 9,98,000 and is an estimate only, not a confirmed contract value (public tender, not a customer/export).
HS code, port, incoterm, seller identity, award status and fulfilment start trigger are UNVERIFIABLE from the facts used here.
"""

# Planning document (no obligation trigger words by design). Durations are
# TYPICAL planning assumptions, not tender facts and not supplier promises.
TENDER_PLANNING = f"""PUBLIC TENDER PLANNING NOTE - NOT A CUSTOMER RECORD AND NOT AN EXPORT.
Source: {SOURCE_URL}
Bid {BID_ID} is dated 30-01-2026 (public tender, not a customer/export).
The tender window is 15 days and the start trigger is UNVERIFIABLE from the facts used here.
For demo arithmetic only, the planning anchor is the bid date 30 January 2026 and the window ends 14 February 2026.
Planning assumption chain totalling 15 days: order confirmation 1 day, production 8 days, inspection 2 days, packing 2 days, transport to Gwalior 2 days.
These stage durations are typical planning assumptions with zero slack, not supplier commitments.
Estimated bid value Rs 9,98,000 is an estimate only (public tender, not a customer/export).
No monetary consequence term is verified from the facts used here, so exposure stays UNVERIFIABLE.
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

    # 1. Shipment. Unknowns stay null / UNVERIFIABLE. contract_value
    # carries the estimated bid value, labelled as an estimate in
    # payment_terms; it is not a confirmed contract value.
    if sid is None:
        s, ship = call("POST", "/shipments", {
            "shipment_reference": REFERENCE,
            "buyer_name": "Army Recruiting Office Gwalior "
                          "(public tender, not a customer/export)",
            "seller_name": "UNVERIFIABLE - tender bidder/seller not in "
                           "facts used here (public tender, not a "
                           "customer/export)",
            "product_description": "Cotton T-shirts "
                                   "(public tender, not a customer/export)",
            "hs_code": None,
            "destination_country": "India - Gwalior consignee "
                                   "(public tender, not a customer/export)",
            "port_of_loading": None,
            "incoterm": None,
            "currency": "INR",
            "quantity": "5000",
            "quantity_unit": "pcs",
            "contract_value": "998000",
            "expected_delivery_date": None,
            "latest_shipment_date": None,
            "payment_terms": "Estimated bid value Rs 9,98,000 (estimate "
                             "only, not a confirmed contract value); "
                             f"bid {BID_ID} dated 30-01-2026 "
                             "(public tender, not a customer/export)",
            "has_iec": None, "has_ad_code": None, "has_gst_lut": None,
            "igst_paid": None, "has_rcmc": None, "msme": None,
            "imported_inputs": None, "transport_mode": None,
        })
        log("create shipment", s, ship)
        assert s == 201, ship
        sid = ship["id"]
        print("SHIPMENT_ID", sid)

    # 2. Upload + extract tender documents via Vachan.
    s, r = call("GET", f"/shipments/{sid}/vachan/documents")
    existing_docs = {}
    if s == 200 and isinstance(r, list):
        for item in r:
            doc = item.get("document") or {}
            if doc.get("filename"):
                existing_docs[doc["filename"]] = doc.get("id")
    docs = {}
    for name, dtype, fn, content, sender in [
        ("summary", "other", "GEM-TENDER-case-2-summary.txt",
         TENDER_SUMMARY, "Public GeM tender record (not a customer/export)"),
        ("planning", "other", "GEM-TENDER-case-2-planning.txt",
         TENDER_PLANNING, "Public GeM tender record (not a customer/export)"),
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

    # 3. Confirm obligations proposed from the tender summary document.
    s, r = call("GET", f"/shipments/{sid}/obligations")
    log("list obligations", s, r, f"count={len(r.get('items', []))}")
    for o in r.get("items", []):
        if (o["source"]["document_id"] == docs["summary"]
                and o["confirmation_status"] == "proposed"):
            s2, r2 = call(
                "PATCH",
                f"/shipments/{sid}/obligations/{o['id']}/decision",
                {"decision": "confirm",
                 "reviewer_note": f"GeM tender Case 2 ({LABEL}): confirmed "
                                  f"from public tender summary, bid {BID_ID}, "
                                  f"source {SOURCE_URL}"})
            log(f"confirm {o['obligation_type']}", s2, r2)
    s, r = call("GET", f"/shipments/{sid}/obligations")
    confirmed = [o for o in r.get("items", [])
                 if o["confirmation_status"] == "confirmed"]
    print("CONFIRMED_OBLIGATIONS", len(confirmed),
          [o["obligation_type"] for o in confirmed])

    # 4. Operations records: PLANNED fulfilment chain inside the 15-day
    # window. Durations are TYPICAL planning assumptions (zero slack),
    # not tender facts and not supplier commitments. Dates are anchored
    # at the bid date for demo arithmetic only.
    src = (f"Public GeM tender ({LABEL}), bid {BID_ID}: {SOURCE_URL}; "
           "stage durations are TYPICAL planning assumptions")
    recs = [
        ("gem-order-confirmation", "procurement",
         "Order confirmation after tender award (planned; public tender, "
         "not a customer/export)",
         1, [], "2026-01-30", "2026-01-31"),
        ("gem-production", "production",
         "Production of 5,000 cotton T-shirts (planned; public tender, "
         "not a customer/export)",
         8, ["gem-order-confirmation"], "2026-01-31", "2026-02-08"),
        ("gem-inspection", "inspection",
         "Inspection against tender specification, detail UNVERIFIABLE "
         "(planned; public tender, not a customer/export)",
         2, ["gem-production"], "2026-02-08", "2026-02-10"),
        ("gem-packing", "packing",
         "Packing for Gwalior consignee (planned; public tender, "
         "not a customer/export)",
         2, ["gem-inspection"], "2026-02-10", "2026-02-12"),
        ("gem-transport-gwalior", "transport",
         "Transport and handover at Army Recruiting Office Gwalior "
         "(planned; public tender, not a customer/export)",
         2, ["gem-packing"], "2026-02-12", "2026-02-14"),
    ]
    s, r = call("GET", f"/shipments/{sid}/operations/records")
    existing_recs = {i.get("external_id") for i in r.get("items", [])}
    for ext, typ, name, dur, deps, ps, pf in recs:
        if ext in existing_recs:
            print(f"record {ext}: already exists, skipped")
            continue
        body = {"external_id": ext, "record_type": typ, "name": name,
                "duration_days": dur, "depends_on": deps,
                "status": "planned", "provenance": "TYPICAL", "source": src,
                "planned_start": ps, "planned_finish": pf, "due_date": pf,
                "metadata": {"public_tender": True, "not_a_customer": True,
                             "not_an_export": True, "bid_id": BID_ID,
                             "estimated_bid_value_inr": "998000",
                             "source_url": SOURCE_URL}}
        s, r = call("POST", f"/shipments/{sid}/operations/records", body)
        log(f"record {ext}", s, r)

    # Pending operations event: a labelled planning scenario (not a
    # tender fact) - what if production slips 2 days inside a zero-slack
    # 15-day window. Left PENDING for the demo walkthrough.
    s, r = call("GET", f"/shipments/{sid}/operations/events")
    if r.get("items"):
        print(f"operations events already exist ({len(r['items'])}), skipped")
        s = None
    if s is not None:
        s, r = call("POST", f"/shipments/{sid}/operations/events", {
            "record_external_id": "gem-production",
            "event_type": "production_slip_scenario",
            "shift_days": 2,
            "source": f"Planning scenario ({LABEL}), not a tender fact: "
                      f"{SOURCE_URL}",
            "provenance": "USER_INPUT",
            "evidence": "Planning scenario only (public tender, not a "
                        "customer/export): if production slips 2 days, "
                        "the zero-slack 15-day window is breached.",
            "planning_date": PLANNING_DATE,
            "deadline": DEADLINE,
        })
        log("operations event +2d scenario (PENDING)", s, r,
            json.dumps(r)[:300])

    # Simulate 0-day + confirm -> baseline impact report (records
    # unchanged), as in the Al Noor / S.S. Mills seeds.
    s, r = call("GET", f"/shipments/{sid}/operations/reports")
    if r.get("items"):
        print(f"operations reports already exist ({len(r['items'])}), "
              "simulation skipped")
        s = None
    if s is not None:
        s, r = call("POST", f"/shipments/{sid}/operations/simulate",
                    {"planning_date": PLANNING_DATE, "deadline": DEADLINE,
                     "record_external_id": "gem-production",
                     "shift_days": 0})
        log("simulate 0-day production", s, r, json.dumps(r)[:300])
        if s == 200 and r.get("simulation_id"):
            s2, r2 = call(
                "POST",
                f"/shipments/{sid}/operations/simulate/{r['simulation_id']}/confirm",
                {})
            log("confirm simulation (report)", s2, r2, json.dumps(r2)[:300])

    # Ops feasibility calculate (before main PUT: calculate overwrites the
    # stored feasibility, so the main plan is written last, as in Al Noor).
    s, r = call("POST", f"/shipments/{sid}/operations/feasibility/calculate",
                {"planning_date": PLANNING_DATE, "deadline": DEADLINE,
                 "holidays": []})
    log("ops feasibility calculate", s, r,
        f"status={r.get('status')} critical={r.get('critical_path')} "
        f"milestones={len(r.get('milestones', []))}")

    # 5. Main feasibility plan mirroring the same chain.
    tasks = [{"id": e, "name": n, "duration_days": d,
              "provenance": "TYPICAL", "depends_on": deps}
             for e, t, n, d, deps, ps, pf in recs]
    s, r = call("PUT", f"/shipments/{sid}/feasibility",
                {"planning_date": PLANNING_DATE, "deadline": DEADLINE,
                 "tasks": tasks})
    log("PUT feasibility plan", s, r,
        f"status={r.get('status')} milestones={len(r.get('milestones', []))} "
        f"critical={r.get('critical_path')}")

    # 6. Money exposure: honest abstain. No penalty clause is verified
    # from the tender facts used here, so the exposure is created with
    # no reviewed terms on the confirmed delivery obligation and the
    # engine records UNPRICED_RISK with no amount. The estimated bid
    # value Rs 9,98,000 is never used as a penalty base.
    s, r = call("GET", f"/shipments/{sid}/obligations")
    delivery_obl = [o for o in r.get("items", [])
                    if o["confirmation_status"] == "confirmed"
                    and o["requirement"].startswith("Delivery period")]
    s, r = call("GET", f"/shipments/{sid}/exposures")
    if r.get("items"):
        print(f"exposures already exist ({len(r['items'])}), skipped: "
              f"{[(i.get('exposure_type'), i.get('amount')) for i in r['items']]}")
    elif delivery_obl:
        s, r = call("POST", f"/shipments/{sid}/exposures", {
            "obligation_id": delivery_obl[0]["id"],
            "delay_days": None,
            "terms": None,
            "interaction": "single",
            "additional_clauses": [],
        })
        log("exposure abstain (UNPRICED_RISK)", s, r, json.dumps(r)[:400])
    else:
        print("WARNING: no confirmed delivery obligation; exposure skipped")

    # 7. Evaluate + Tithi replay on the planning-anchor dates.
    s, r = call("POST", f"/shipments/{sid}/evaluate",
                {"evaluation_date": PLANNING_DATE, "event_type": "shipment",
                 "reason": f"GeM tender Case 2 ({LABEL}): evaluation at "
                           "bid-date planning anchor"})
    log("evaluate", s, r,
        f"verdict={r.get('verdict')} blockers={len(r.get('blockers', []))} "
        f"warnings={len(r.get('warnings', []))} "
        f"unverifiable={len(r.get('unverifiable_items', []))} "
        f"summary={r.get('exposure_summary')}")
    s, r = call("POST", f"/shipments/{sid}/tithi/replay",
                {"event_date_from": "2026-01-30",
                 "event_date_to": "2026-02-14", "event_type": "shipment"})
    log("tithi replay", s, r,
        json.dumps({k: (len(v) if isinstance(v, list) else v)
                    for k, v in r.items()
                    if k not in ("evaluation_before",
                                 "evaluation_after")})[:500])

    # 8. Panel verification (read-only; evaluate re-run is idempotent).
    # Amendments is honestly empty: no amendment/corrigendum is in the
    # tender facts used here, and none is invented.
    print("--- PANEL VERIFICATION ---")
    verify_panels(sid)
    print(f"SEEDED id={sid} reference={REFERENCE} "
          f"confirmed_obligations={len(confirmed)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
