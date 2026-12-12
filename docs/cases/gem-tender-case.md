# GeM Tender — Case 2 (Demo Shipment)

**Labelling (mandatory): public tender, not a customer/export.** This is a
public Government e-Marketplace (GeM) tender seeded only to demonstrate
the obligations → timeline → exposure → verdict flow on real, public
facts. It is not a customer order, not a pilot, not a live deployment,
and not an export — the consignee is domestic (Gwalior). ExportSarthi
was not used in this tender.

Source: https://bidplus.gem.gov.in/showbidDocument/8902740
Bid: GEM/2026/B/7165991, dated 30-01-2026.

Seed script: `scripts/seed_gem_tender_case.py` (API-only, reference
`GEM-TENDER-CASE-2`, idempotent-ish / resume-safe: re-running reuses the
existing shipment and completes only missing stages). Seed against a
`DEMO_MODE` backend and do not restart it afterwards — in-memory seed
data would be wiped.

Known backend quirk the script works around: in DEMO_MODE the in-memory
Vachan repository is rebuilt per request (`adapt_repository`), so
processing records do not survive between upload and extract and Vachan
extract returns 404 "Document processing record ... was not found". The
script falls back to the main `POST /documents/{id}/extract` endpoint,
which reads the same stored document from the shared repository and
persists the same obligation proposals.

## Facts (from the public tender)

| Field | Value | Provenance |
|---|---|---|
| Buyer / consignee | Army Recruiting Office Gwalior (Department of Military Affairs, Indian Army, Ministry of Defence per tender) | Public tender |
| Product | Cotton T-shirts | Public tender |
| Quantity | 5,000 pcs | Public tender |
| Delivery period | 15 days, to Gwalior | Public tender |
| Estimated bid value | Rs 9,98,000 (estimate only, not a confirmed contract value) | Public tender |
| Bid | GEM/2026/B/7165991, dated 30-01-2026 | Public tender |
| HS code, port, incoterm, seller/bidder identity, award status, detailed specification, penalty terms, delivery start trigger | Not in the facts used here — left blank / UNVERIFIABLE | Unknown |

Derived figure: Rs 199.60 per piece (9,98,000 / 5,000) from the
estimated bid value — an estimate-derived number, not a quoted price.

## How it is seeded (same shape as Al Noor / S.S. Mills)

1. Shipment created via API: currency INR, quantity 5,000 pcs,
   `contract_value` carries the estimated bid value Rs 9,98,000 labelled
   as an estimate in payment terms, destination "India — Gwalior
   consignee", unknowns null/UNVERIFIABLE, expected delivery date left
   blank because the 15-day start trigger is unverifiable.
2. Two tender documents uploaded through Vachan (summary + planning
   note), both labelled "public tender, not a customer/export",
   extracted, and the proposed obligations from the summary confirmed
   with the bid ID and source URL in the reviewer note: quantity
   (5,000 cotton T-shirts), delivery (15 days to Gwalior), and
   specification check (match tender specification; detail
   UNVERIFIABLE).
3. Operations records are a PLANNED fulfilment chain inside the 15-day
   window: order confirmation 1d → production 8d → inspection 2d →
   packing 2d → transport/handover at Gwalior 2d. Stage durations are
   TYPICAL planning assumptions totalling exactly 15 days (zero slack),
   not tender facts and not supplier commitments. Dates are anchored at
   the bid date 2026-01-30 (deadline 2026-02-14) for demo arithmetic
   only. A PENDING operations event carries a labelled planning
   scenario — production slips 2 days — for the demo walkthrough; it is
   not a tender fact.
4. Feasibility plan mirrors the same chain (planning 2026-01-30,
   deadline 2026-02-14); zero slack reads at-risk.
5. Money exposure: honest abstain. No penalty clause is verified from
   the tender facts used here, so the exposure on the confirmed
   delivery obligation is `UNPRICED_RISK` with no amount. The estimated
   bid value is never used as a penalty base, and no penalty is
   invented.
6. Evaluation and Tithi replay run on the planning-anchor dates
   (Jan–Feb 2026).

No amendment is seeded: no amendment/corrigendum is in the tender facts
used here, so the amendments panel is honestly empty for this shipment.
No incentive exposure is seeded: this is a domestic tender, not an
export, and scheme eligibility is not in the source.

## Demo line

"A 15-day window with zero slack: the plan fits exactly, so any slip is
a breach — and with no verified penalty clause, ExportSarthi prices
nothing and says UNPRICED_RISK instead of inventing a number."

## What this proves / does not prove

- Proves: a real public tender handled by the same obligations →
  timeline → exposure → verdict flow as the simulated demo, including
  abstaining on money when terms are unverified.
- Does not prove: customer usage, pilot results, tender award, or that
  ExportSarthi was involved in the tender.

Tender details should be re-checked against the GeM bid document before
external publication.
