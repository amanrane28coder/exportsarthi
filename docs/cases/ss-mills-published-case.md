# S.S. Mills — Published Court Case (Demo Shipment)

**Labelling (mandatory): based on a published court case. Not a customer,
not a pilot, not a live deployment.** ExportSarthi was not used in this case;
it is seeded only to demonstrate the failure mode on real, public facts.

Source: https://www.consumercourt.in/judgment/ms.-s.s.-mills3-ors._vs_chairman-jammukashmir-bank-ltd.anr.

Seed script: `scripts/seed_ss_mills_case.py` (API-only, reference
`SS-MILLS-PUBLISHED-CASE`, idempotent-ish / resume-safe: re-running reuses
the existing shipment and completes only missing stages). Seed against a
`DEMO_MODE` backend and do not restart it afterwards — in-memory seed data
would be wiped.

Known backend quirk the script works around: in DEMO_MODE the in-memory
Vachan repository is rebuilt per request (`adapt_repository`), so processing
records do not survive between upload and extract and Vachan extract
returns 404 "Document processing record ... was not found". The script
falls back to the main `POST /documents/{id}/extract` endpoint, which reads
the same stored document from the shared repository and persists the same
obligation proposals.

## Facts (from the published case)

| Field | Value | Provenance |
|---|---|---|
| Exporter | M/s S.S. Mills, Tirupur (knitted garments) | Published case |
| Buyer | M/s Lynx Trading Co. Ltd, via agent M/s Sheriff and Sons | Published case |
| Product | Blue cotton basic T-shirts | Published case |
| Quantity | 21,000 pcs | Published case |
| Order value | Rs 11,34,000 (Rs 54 per piece, derived) | Published case / derived |
| Advance received | Rs 3,00,000 | Published case |
| Letter of credit | Rs 8,34,000, dated 23 Mar 2004 | Published case |
| Delivery | 25 Mar 2004 to the buyer's agent; accepted 26 Mar 2004 | Published case |
| Documents | Submitted 26 Mar 2004; forwarded to issuing bank 24 Apr 2004 (29-day gap) | Published case |
| Outcome | Bank refused to honour the LC; State Commission directed payment of Rs 8,34,000 (30 Jul 2013); appeal record 29 Nov 2022 | Published case |
| HS code, port, vessel, packing, destination country, incoterm | Not in source — left blank / UNVERIFIABLE | Unknown |

Derived figures: Rs 54 per piece (11,34,000 / 21,000); LC amount is 73.5%
of order value; advance is 26.5% of order value.

## How it is seeded (same shape as the Al Noor simulated demo)

1. Shipment created via API: currency INR, quantity 21,000 pcs, contract
   value Rs 11,34,000, case dates in 2004, unknowns null/UNVERIFIABLE.
2. Two case documents uploaded through Vachan (summary + timeline), both
   labelled "published court case, not a customer", extracted, and the
   proposed obligations from the summary confirmed with the source URL in
   the reviewer note.
3. Operations records mirror the timeline as a dependency chain:
   LC issued → delivery to agent → acceptance → documents submitted →
   documents forwarded (29 days) → LC refusal (refusal date not in source,
   left blank). A PENDING operations event carries the 29-day forwarding
   gap for the demo walkthrough.
4. Feasibility plan mirrors the same chain (planning 23 Mar 2004, deadline
   24 Apr 2004).
5. Money exposure: Rs 8,34,000 as a documentary fixed-amount exposure on
   the confirmed letter-of-credit obligation. This is the published-case
   amount at risk, **not** a penalty clause — the case has no penalty term,
   and none is invented.
6. Evaluation and Tithi replay run on the case dates (April 2004).

No amendment is seeded: the source records no amendment, so the amendments
panel is honestly empty for this shipment. No incentive exposure is seeded:
scheme eligibility for a 2004 shipment is not in the source.

## Demo line

"The goods were accepted. The money was not. ExportSarthi prices that gap
before dispatch, not after refusal." The 29-day document-forwarding gap is
the hook: document presentation is a dated obligation with money attached,
not paperwork after the fact.

## What this proves / does not prove

- Proves: a real failure mode with real money at risk, handled by the same
  obligations → timeline → exposure → verdict flow as the simulated demo.
- Does not prove: customer usage, pilot results, or that ExportSarthi was
  involved in the case.

Case details should be re-checked against the judgment text before external
publication.
