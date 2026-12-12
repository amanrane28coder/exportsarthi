# Regulatory and Financial Intelligence Workstream

## Scope and status

Workstream: Tithi effective-dated rule review/replay and Money-at-Risk penalties/incentives.

Contract: OpenAPI 3.1.0, version 0.2.0 in [`../contracts/openapi.yaml`](../../contracts/openapi.yaml). The module view in [`../../contracts/modules/regulatory-finance.yaml`](../../contracts/modules/regulatory-finance.yaml) references the authoritative contract rather than defining a second schema.

The backend is authoritative for rule applicability, penalty arithmetic, incentive applicability, amounts and final evaluations. Frontend controls collect reviewer/input data and render API responses; they do not calculate legal amounts or decisions.

## Official source registry

The source allowlist currently registers DGFT, CBIC, RBI, ICEGATE, APEDA and MPEDA. This is a registry of candidate primary authorities, not a claim that every authority has a verified integration or a complete catalogue.

The only initial numerical schedule is the RoDTEP Appendix 4R row:

| Field | Value |
|---|---|
| Scheme | RoDTEP |
| HS scope | `03061610` — Accelerated Freeze Dried |
| Effective period | 10 October 2024 through 31 December 2026 |
| Rate / cap | 2.2% of FOB value, capped at INR 69/kg |
| Destination scope | Unrestricted in the inspected schedule row; no destination-specific rate is inferred |
| Export category | DTA only in this initial record |
| Initial state | Source-marked verified, proposed and inactive pending independent human approval |

Primary references:

- [DGFT RoDTEP page](https://www.dgft.gov.in/CP/?opt=rodtep)
- [DGFT Appendix 4R effective 10 October 2024](https://content.dgft.gov.in/Website/Appendix+4R+wef+10th+October+2024.pdf)
- [DGFT Notification No. 41/2026-27](https://content.dgft.gov.in/Website/dgftprod/be0b7ef2-e1e3-48a1-adc8-529ba4de48c5/RODTEP%20NOTIFICATION.pdf), dated 30 September 2026, stating continuation through 31 December 2026
- [DGFT tariff-alignment annex](https://content.dgft.gov.in/Website/dgftprod/a56241f4-bcf6-4bc4-99c1-70051f7c19eb/Changes%20in%20Tariff%20Items%20under%20RoDTEP%20Schedule%204R%20and%204RE%20consequent%20to%20the%20amendment%20of%20the%20First%20Schedule%20to%20the%20Customs%20Tariff%20Act.pdf)
- [DGFT Appendix 4R/4RE changes notice](https://content.dgft.gov.in/Changes+to+be+made+in+Appendix+4R+and+Appendix+4RE.pdf)

The continuation notice's legally precise effective-from interpretation is intentionally unresolved. Its Tithi record has no `effective_from`, remains proposed and does not activate in shipment evaluation. Neither synthetic nor destination-specific tariff rates are seeded. Duty Drawback, RoSCTL, Advance Authorisation and FTA schemes have calculation request types but no production schedule records or assumed rate data.

## API and review lifecycle

- `GET /regulatory/sources`, `GET /regulatory/rules`, `GET /regulatory/incentive-schedules` expose the allowlisted sources and versioned catalogue.
- `POST /regulatory/notifications/import` accepts structured metadata, the primary URL and a source excerpt. It checks HTTPS and allowlisted government hosts, prevents duplicate notification references, links version families and stores the rule as proposed/unverified.
- This endpoint does **not** download, OCR, parse or cryptographically verify the source document. The importing user must verify and provide the excerpt; the human review endpoint is a second gate.
- `POST /regulatory/rules/{rule_id}/review` requires a reviewer, verified source status and an effective-from date before approval. It records an audit event and returns matching affected shipment identifiers. Stale/disputed sources cannot be activated.
- `GET /regulatory/rules/{rule_id}/versions` returns the full version family; replay explanations carry source URL, notification reference, publication/effective dates, active conditions and changed conditions.
- Incentive schedules likewise remain proposed on import. Only a source-verified human approval enables a calculation.
- `POST /shipments/{shipment_id}/tithi/replay` compares two explicit dates and returns the before/after aggregate evaluations.
- `POST /shipments/{shipment_id}/exposures` prices only confirmed clauses with reviewed typed terms and exact source evidence. Multiple clauses require an explicit interaction choice and one currency; unresolved interaction remains unpriced.
- `POST /shipments/{shipment_id}/exposures/incentives` records a source-linked result as verified, unverified or not eligible. It uses Decimal inputs and refuses unsupported stacking.

The frontend module is [`../../../frontend/src/modules/regulatory-finance/RegulatoryFinancePanel.tsx`](../../../frontend/src/modules/regulatory-finance/RegulatoryFinancePanel.tsx). Notification registration UI is deliberately labelled as metadata/excerpt entry, not automated import. Review and calculation forms call the backend endpoints and display returned statuses, sources, formulas and amounts.

Reviewer IDs are caller-supplied strings, not authenticated identities. These review endpoints are demo/workstream functionality and must not be exposed as production approval controls until authentication, authorization and reviewer audit identity are implemented.

## Penalty structures

Supported explicit terms: daily percentage, fixed amount, tiered daily percentage, quantity shortfall and documentary amount. Daily penalties accept contract/shipment value bases, grace days and an optional cap. Terms and amounts are decimal-safe; the API does not perform FX conversions. Required calculation inputs are rejected rather than filled with assumptions. Unpriced or unresolved terms remain without an amount.

## Data and persistence

- Migration: [`../../../supabase/migrations/006_tithi_finance.sql`](../../../supabase/migrations/006_tithi_finance.sql)
- Domain services: `backend/app/modules/regulatory_finance/`
- In-memory catalogue entries are proposed and inactive; persistence stores source JSON, rule versions and schedule JSON in PostgreSQL tables, with append-only review/import audit records.
- SQLite in persistence tests is test-only. This workstream does not use or add a SQLite production adapter.
- Migration has not been applied to a human-owned Supabase project as part of this workstream; live database/Storage behavior is not claimed.

## Verification

Focused backend coverage exercises effective-date replay, HS/destination scope, review-gated activation, official-host validation, duplicate imports, exact source explanations, Decimal penalty/cap/grace behavior, incentive scope/date/stacking and persistence/audit restoration. Frontend module coverage verifies review gating and submits terms without calculating amounts in React.

Run from `backend/`: `python -m pytest tests -q`.

Run from `frontend/`: `npm test -- --run`, `npm run build`, `npm run lint`.

Validate the root API contract: `npx --yes @apidevtools/swagger-cli validate docs/contracts/openapi.yaml`.

## Remaining verification and handoff

- Implementation commit: `490aa11` (`feat(regulatory-finance): add reviewed Tithi and incentive workflows`), pushed to `origin/feature/tithi-finance`; handoff status commit `6283d96` is also pushed.
- Independently verify the catalogue's source interpretation and the continuation effective date before activating either seeded record.
- Add official schedules only after primary-source review; no unsupported scheme stacking or missing rates should be filled in.
- The notification importer is structured/manual, not a document-fetch/parser pipeline.
- Apply migration 005 to Supabase and test live persistence only after the human environment/configuration step. No secret was opened or used.
- Frontend status is owned by the frontend agent and must be updated there after it pulls and verifies this integration.
