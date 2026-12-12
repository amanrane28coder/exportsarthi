# AGENTS.md — ExportSarthi

Instructions for any AI agent working in this repository. Read before editing.

## Product

- **ExportSarthi** — Team Void, LogiTHON 3.0 (Softlink Global), Problem Statement 2:
  AI-powered export documentation & intelligence assistant for Indian MSME exporters,
  built around sponsor XportPRO. PS2 is locked; do not drift into PS1
  (logistics-provider marketplace).
- **Spine (one question, every screen):** "Is this shipment ready to file, and if
  not, what's missing?"
- **Identity is locked.** Additive modules only. No rebrand, no replacement
  product, no removing existing gate/checklist/incentive features. Module names
  (Vachan, Tithi) are internal labels, never the headline.
- **Mentor direction:** research logistics & supply of the related topic and adapt
  around it — physical chain (supplier → production → QC → packing → transport →
  CFS/LEO → SI/VGM cut-offs → vessel) behind the documents.
- **Positioning:** XportPRO generates/manages documents; ExportSarthi proves
  whether they satisfy buyer obligations and prices money at risk. Never pitch
  document generation, masters, licence tracking, or e-invoice as our innovation —
  sponsor already ships those. AI validation sits in sibling ImpexIQ; never claim
  "sponsor has no AI".

## Architecture

- Static HTML/CSS/JS, GitHub Pages, offline-first, zero server, zero API keys,
  exporter documents never leave the browser.
- `core.js` — deterministic engine (UMD, pure functions, testable in Node).
- `supply-data.js` — supply/logistics data core; every data point is
  `{value, unit, source, confidence, asOf}` with confidence one of
  verified / typical / your input / unverifiable.
- `app.js` — UI only; rules never live in UI code.
- `localStorage` — shipment repository.
- Roadmap only (do not build in finale): FastAPI + PostgreSQL/SQLite ingestion,
  Docling (MIT) PDF/table extraction, docTR (Apache-2.0) OCR, Instructor +
  LLM structured extraction. Client-side PDF.js/SheetJS are the only near-term adds.
- No React rewrite, no multi-agent orchestration, no chatbot, no blockchain.

## Non-negotiable rules

1. **Deterministic engine decides.** AI/LLM may assist extraction/interpretation
   only; it never declares compliance, never does money math, never suppresses
   or invents a finding. System must work if every LLM disappears.
2. **Evidence before judgement.** Every finding carries source quote (verbatim)
   + rule citation/basis. No source → no green.
3. **Abstain honestly.** Unknown evidence = `Unverifiable / Needs Evidence`.
   Never fake green. Coverage buckets: obligation / informational / unreviewed —
   unparsed content is surfaced, never silently dropped.
4. **No invented rates or stats.** Incentive/freight/penalty numbers only from
   cited notification, buyer's own clause, or user input. No clause number =
   "unpriced risk". Simulated/demo data labelled as simulated.
5. **`applies_if` ≠ `satisfied_if`.** An applicable requirement the exporter
   already holds (certificate, registration) is satisfied, not a blocker.
6. **READY TO FILE must be reachable.** Enumerate gate input combinations in
   tests; readiness score must agree with verdict (never 4/4 beside BLOCKED).
7. **Dated rulepacks (Tithi).** Every statutory rule has source + effective
   date; evaluate against shipment/event date; stale rule = flagged, not
   silently applied.
8. **Amendments:** latest timestamp is not automatically binding. Propose
   supersession, human confirms. Confirmed amendment re-runs obligations,
   supply, logistics, exposure, verdict.

## Known defects to fix (original single-file build)

- Insurance unconditional `warn` makes READY unreachable (0/7,168 combos).
- Food/pharma rules block regardless of possession; no "I hold this" input.
- Score = holdings/4 shown beside BLOCKED.
- Garments ITC-HS Ch. 61–63 claim **RoSCTL, not RoDTEP** (PIB/Ministry of
  Textiles). No scheme-stacking exclusions (RoDTEP / Duty Drawback / Advance
  Authorisation / EOU / SEZ appendices) — implement only verified exclusions.
- **AD Code conflict:** repo wording is port-specific; other research says one
  ICEGATE registration covers all locations (DG Systems Advisory 10/2022).
  Resolve from primary CBIC/ICEGATE source before demoing either claim.
- GST LUT: no LUT = IGST-paid route (cash-flow decision), not automatic hard
  block — verify against primary source.
- IEC: add annual update/confirmation window check (DGFT, Apr–Jun).
- RCMC: chapter/council-specific and benefit-linked, not generic.
- No HS code input in original; rules must key off confirmed HS, not product names.

## Modules

- **Gate** — IEC / AD Code / GST LUT / RCMC, destination + product rules,
  document checklist, incentive map, readiness verdict. Locked core; keep
  every `basis` citation.
- **HS suggestion** — describe product → candidates with matched terms →
  exporter confirms/rejects. Abstain on vague input. Never authoritative
  classification. Confirmed HS flows into record, gate, incentives, alerts.
- **Document intake + extraction** — PO / Commercial Invoice / Packing List /
  Shipping Instructions; buyer, seller, HS, qty, price, currency, weights,
  Incoterm, ports. Paste/.txt today; PDF/OCR is roadmap, do not claim it.
- **Discrepancy engine** — field × document comparison, severity
  (blocks shipment vs warning), arithmetic checks, expected-absent fields
  (e.g. invoice no. on PO) must not false-flag.
- **Verified record + generation** — accept verified value → single source of
  truth → corrected Invoice/Packing/SI, download + print/PDF.
- **Vachan (obligation ledger)** — buyer PO/email/spec obligations with
  verbatim quotes; fulfilled / unfulfilled / unverifiable.
- **Exposure** — money-at-risk priced only from buyer's own penalty clauses;
  fix evidence → exposure collapses live.
- **Tithi** — effective-dated statutory rules + incentive eligibility.
- **Supply & logistics** — timeline (9 stages, owner/document/slack/status),
  delay propagation to hard cut-offs (gate-in, LEO, SI, VGM), data core with
  BOM, backward planning from vessel, FCL/LCL/air break-even vs chargeback.
- **Repository** — save/search past shipments in localStorage.
- **Planned:** Amendment-to-Feasibility Replay (buyer amendment → dependency
  propagation → verdict/exposure recompute). Not built until tests prove it.

## Demo

- Seeded demo only on stage: garments → UAE, 5,000 pcs cotton T-shirts
  HS 610910 @ USD 4.20 = USD 21,000 FOB Nhava Sheva → Jebel Ali, ship by
  20 Dec, documents due 23 Dec. FX ₹89/USD is a labelled assumption.
- Numbers: 11 discrepancies (8 blockers, 3 warnings); 9 obligations,
  USD 420 + 150 + 840 = **USD 1,410 at risk → USD 0** after fixes;
  1,348 kg fabric, 100 cartons = 9.60 CBM, gross 1,520 kg, order fabric by
  20 Nov for 20 Dec vessel, air pays iff premium ≤ USD 3,360.
- Safe path: money first ($1,410 → verbatim quote → abstention → fix → $0),
  seeded clicks in DEMO.md order, offline copy + backup video ready.
- **Do not claim:** PDF/scan/Excel OCR, live incentive/freight rates,
  XportPRO API integration, eval accuracy %, customer savings, full tariff
  database, LC/UCP engine, FTA rules-of-origin engine.

## Workflow

- Tests: `node tests.js` — all must pass; add regression test for every bug fix;
  label results assistant-run vs independently verified.
- Verify in a real browser (desktop + mobile width + projector-readable)
  before calling anything done; node tests alone are not a demo proof.
- Merge into this repo additively; restore condensed original rules
  (Kimberley Process, insurance document item, APEDA) with citations.
- After any push, verify the exact live Pages URL judges will open
  (incognito + phone), record HEAD SHA, keep offline copy, then freeze.
- **Never push to `main` without Aman's explicit approval** naming that push.
  Side branches only unless told otherwise. No merge without approval.
- Confirm team footer before push (repo lists Omkar Musale; recorded LogiTHON
  team is Aman + Harsh — unresolved).
- Licence: respect OSS licences; never copy GPL/unlicensed/proprietary code
  (e.g. india-compliance, impextool, QuickCL, DocuVerify-AI, SupplyGraphAI).
  MIT/Apache patterns only, with attribution.

## Judging

LogiTHON criteria (Unstop, unweighted — no weights/minutes published):
**originality, technical intricacy, feasibility, projected impact.**
Every feature must map to one criterion and a visible demo moment.
Safe numbers only with source/year; never use inverted or undated stats.

## Style

- Terse, direct, technical, evidence-first. File paths + line numbers, commit
  SHAs. Own corrections in one line.
- No competitor comparisons or attacks, in UI or pitch.
- No emoji in UI. Designer-built look, not AI-generated.
- Judged-facing writing: concise, confident, centre team agency.
- Decision-support language only — "ready to file based on evidence provided",
  never a guarantee of customs/buyer outcome; CHA final sign-off.
