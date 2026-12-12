# Backend Agent Status

Status at stack/coordination reset: **the previous Node/Fastify experiment is not the active target implementation**.

- Role: Backend and Intelligence Principal Engineer.
- Active branch: Working-branch.
- Target stack: Python + FastAPI + Pydantic; Supabase PostgreSQL and private Supabase Storage.
- Owned paths: backend application, supabase migrations, docs/contracts/openapi.yaml, backend tests/lockfiles and this file.

## Previous backend clarification
A prior Copilot report describes Node/Fastify + SQLite work on main in commits b1cb7a3, 0877100 and d083b76. Subsequent commits restored main to an earlier state. The inspected Working-branch tree does not contain that Node backend or API contract. Do not build on it as the production backend. Reuse domain ideas only after inspection and deliberate implementation in Python.

## Current phase
PHASE 9 — Persistent PostgreSQL repository and private document Storage adapter.

## Required migration approach
1. Inspect original index.html rules and README.
2. Characterize legacy behaviour with fixtures/tests before porting.
3. Port existing rules into one Python deterministic domain engine.
4. Maintain parity/regression tests; do not maintain two separately modified final decision engines.
5. Commit first usable OpenAPI 3.1 contract for frontend integration.
6. Implement FastAPI services and Supabase persistence/migrations in phases.

## Completed
Python 3.12.9 is available through the local user installation; the repository
has a Python virtual environment under `backend/.venv`.

Persistence continuation:
- Added a SQLAlchemy Core PostgreSQL repository for canonical shipment records,
  documents, extracted facts, obligations, amendments, feasibility plans,
  statutory rules, exposures, evaluations and append-only audit events.
- Kept the in-memory repository as the deterministic test/demo adapter.
- Added private Supabase Storage integration for original bytes with generated
  object keys and compensating object cleanup if metadata persistence fails.
- Added migration 002 for amendments, feasibility plans, evaluations and audit
  events. Existing migration 001 remains the source for canonical tables.
- Added nested transaction support and wrapped multi-record API operations so
  domain state, evaluations and audit events roll back together.
- Added `DEMO_MODE` selection and fail-fast validation of live Supabase
  configuration. Updated `.env.example` and HUMAN_ACTIONS.md with setup steps
  and the selected direct PostgreSQL/SQLAlchemy access method.
- Added restart, Storage metadata/access, rollback, missing-credential, demo
  mode and API upload/error tests. SQLite is test-only; no SQLite production
  path was introduced.

Completed in this phase:
- FastAPI/Pydantic application scaffold.
- Canonical shipment and evidence/evaluation Pydantic models.
- Characterization tests for the legacy index.html gate.
- Legacy gate port preserving IEC, AD Code, GST LUT/IGST, RCMC and destination/product checks.
- Health, shipment create/read/update/list/workspace, evaluate and document/upload/Vachan-list endpoints.
- Exact-quotation Vachan proposal helper; proposals remain proposed and unverifiable until human confirmation.
- In-memory repository remains available for deterministic demo and tests.
- Initial Supabase PostgreSQL migration with canonical tables and RLS enabled.
- Private `shipment-documents` Storage adapter is implemented; live project and
  private-bucket setup remain blocked on human actions.
- Vachan extraction now consumes uploaded UTF-8 TXT/CSV/EML bytes in the clearly
  labelled demo path, verifies exact sentence quotes and character
  spans, creates idempotent proposed obligations, and supports human confirm/reject.
- PDF files are accepted as document metadata but extraction explicitly reports
  that a PDF text/layout adapter is not configured.
- Buyer emails containing revision/amendment language create candidate amendment
  records connected to exact-source proposed obligations.
- A prior obligation is proposed for supersession only when exactly one confirmed
  obligation of that type matches; ambiguous history remains `needs_review`.
- Human-confirmed supersession marks the old obligation superseded, confirms its
  replacement and stores a fresh deterministic evaluation.
- Added user-input feasibility plans with explicit planning date/deadline,
  dependency DAG validation, backward latest-start scheduling, forward earliest
  dates, slack, critical path and provenance-aware statuses.
- Cycles, self-dependencies and missing prerequisite IDs are rejected; unknown
  durations produce `unverifiable`, and `TYPICAL` durations are labelled `at_risk`.
- Added typed statutory-rule records with HS/destination scope, inclusive
  effective dates, source URL, notification reference, verification date and
  verified/disputed/stale source status.
- Tithi replay compares both explicit event dates, reports newly applicable and
  expired rules, and appends source-cited UNVERIFIABLE findings to each dated
  evaluation until required evidence is actually verified.
- No production rule seed data has been added. Tests use explicitly synthetic
  `example.invalid` fixture rules; the live catalogue remains empty rather than
  asserting unverified legal applicability.
- Added Decimal-based daily penalty calculation only for human-confirmed,
  exact-source clauses with an explicit percentage, daily basis, contract-value
  base, currency, shipment value and user-provided delay.
- Missing/ambiguous terms are recorded as `unpriced_risk` with no amount and
  become a warning in the aggregated evaluation. Incentive rates remain unseeded.
- Added graph construction from current shipment, document, obligation,
  amendment, feasibility, scoped statutory rule, exposure and evaluation records.
- Graph edges model evidence, readiness impact, candidate/confirmed
  supersession, schedule prerequisites and obligation-linked exposures.
- Graphs reject missing-node edges and cycles; forward impact tracing is
  deterministic, validates roots and is bounded to 500 nodes. Confirmed
  amendment resolution returns impacted nodes and the refreshed graph.
- Added one evaluation aggregation path for confirmed obligation fulfilment,
  feasibility status, explicit-date Tithi findings, and financial exposure.
- Confirmed obligations that are not satisfied remain blockers or
  UNVERIFIABLE findings based on status and unresolved applicability.
- Missing/unknown schedule data and dated statutory evidence remain
  UNVERIFIABLE; evaluation accepts and returns `evaluation_date` and `event_type`.
- Shipment updates, obligation decisions, feasibility updates, exposures,
  amendment resolution and Tithi replay now refresh/use the shared aggregate.
- Workspace responses now include stored amendments and exposures rather
  than empty placeholders.
- Added a human fulfilment-review endpoint for confirmed obligations. It checks
  evidence-document ownership and UTF-8 source bytes, validates exact quotation
  and character offsets, and requires explicit offsets for repeated quotations.
- Fulfilment review decisions are append-only in obligation history and
  update the aggregate evaluation; the impact graph links evidence documents
  to the obligation. PDF evidence is explicitly rejected until extraction exists.
- OpenAPI contract updated to version 0.1.2 with additive legacy registration fields.
- Direct PostgreSQL/SQLAlchemy via `SUPABASE_DB_URL` is recommended as the primary database access path.
  Storage should use the server-only Supabase SDK and private bucket.

## Files created/modified
- `backend/pyproject.toml`
- `backend/app/**`
- `backend/tests/**`
- `supabase/migrations/001_initial_export_sarthi.sql`
- `docs/contracts/openapi.yaml`
- `backend/app/domain/vachan.py`
- `backend/app/main.py`
- `backend/app/repository.py`
- `backend/tests/test_api.py`
- `backend/tests/test_legacy_gate.py`
- Amendment model and repository functions in `backend/app/models.py` and
  `backend/app/repository.py`
- Amendment timeline and resolution routes in `backend/app/main.py`
- `backend/tests/test_api.py`
- `backend/app/domain/feasibility.py`
- Feasibility input/output models, repository methods, PUT/GET API and OpenAPI
  update to 0.1.3.
- `backend/tests/test_feasibility.py`
- `backend/app/domain/tithi.py`, Tithi models/repository/API/tests, and
  OpenAPI update to 0.1.4.
- `backend/app/domain/money.py`, Money exposure model/repository/API, source
  verification tests, and OpenAPI update to 0.1.5.
- `backend/app/domain/impact_graph.py`, graph API/workspace integration,
  amendment impact response, OpenAPI update to 0.1.6 and graph tests.
- `backend/app/models.py`, `backend/app/main.py`, API regression tests and
  OpenAPI update to 0.1.7 for cross-module evaluation aggregation.
- `backend/app/models.py`, `backend/app/repository.py`,
  `backend/app/domain/impact_graph.py`, `backend/app/main.py`,
  `backend/tests/test_api.py` and OpenAPI 0.1.8 for source-grounded fulfilment review.

## Packages installed
| Package | Version | Purpose | Licence |
|---|---|---|---|
| fastapi | 0.115.12 | API framework | MIT |
| uvicorn | 0.34.2 | ASGI server | BSD-3-Clause |
| pydantic | 2.11.5 | Canonical models and validation | MIT |
| pydantic-settings | 2.9.1 | Environment settings | MIT |
| python-multipart | 0.0.20 | Multipart document upload | Apache-2.0 |
| sqlalchemy | 2.0.41 | Direct PostgreSQL adapter | MIT |
| psycopg[binary] | 3.2.9 | PostgreSQL driver | LGPL-3.0 |
| supabase | 2.15.1 | Future server-side Storage/API SDK | MIT |
| pytest | 8.3.5 | Python tests | MIT |
| httpx | 0.28.1 | FastAPI test client transport | BSD-3-Clause | — |

## Tests
Executed on Python 3.12.9:
- `backend/.venv/Scripts/python.exe -m pytest backend/tests -q`
- Result: 45 passed, including persistent repository and Storage adapter tests.
- `npx --yes @apidevtools/swagger-cli validate docs/contracts/openapi.yaml`
- Result: valid OpenAPI 3.1 document at version 0.1.9.
- Verified pulled frontend commits `ada38e9` and `cf26b20`:
  `npm test -- --run` (1 passed), `npm run build`, and `npm run lint` passed.

## API/schema
Backend owns docs/contracts/openapi.yaml.
Contract version: 0.1.9.
Current capability: health, canonical shipment CRUD/list/workspace,
deterministic evaluation, document upload metadata, Vachan candidate creation
from supported text uploads, exact source spans, and human confirm/reject.
Amendment candidate timeline, ambiguity protection, explicit supersession
resolution and reevaluation are also implemented. Feasibility scheduling
supports explicit user planning inputs. Tithi date replay and source tracking
are implemented, but no real rule data is verified/seeded. Explicit buyer
penalty calculation and unpriced risk are implemented. The graph now connects
the current in-memory canonical domain records and supports bounded impact
tracing. The evaluation aggregates confirmed obligations, feasibility, dated
Tithi and exposure outcomes. Automated evidence semantics, authenticated
reviewer identity, verified incentive data, live remote persistence and frontend
integration remain outstanding. The
human review API verifies evidence quotations/spans but does not infer whether
the evidence semantically satisfies an obligation. Persistent storage has only
been verified with local SQLite-backed adapter tests and fake Storage; live
Supabase connectivity and deployment remain unverified.

## Supabase configuration and production gate
The selected access path is direct PostgreSQL through SQLAlchemy using
`SUPABASE_DB_URL`; the server-side Supabase SDK is used only for private
Storage. `DEMO_MODE=true` selects the in-memory repository. `DEMO_MODE=false`
requires `SUPABASE_DB_URL`, `SUPABASE_URL`, and one server-side
`SUPABASE_SECRET_KEY` or `SUPABASE_SERVICE_ROLE_KEY`.

The human must create a project, configure the private `shipment-documents`
bucket, apply migrations 001 and 002, and verify live reads/writes. Do not claim
live persistence or production readiness before that verification. The API
currently has no user authentication or shipment-level authorization; those
and tenant isolation must be implemented and security-reviewed before
multi-user/production use.

## Latest commit
Persistence adapter implementation: `3de755c`.
Documentation reset commit: `7a6f1af`.
Implementation commit/push: `2f362c1`, `348b11a` pushed to `Working-branch`.
Vachan slice commit/push: `eba2e1a`.
Amendment slice commit/push: `7bc676f`.
Feasibility slice commit/push: `8119a87`.
Tithi slice commit/push: `533ae2c`.
Money-at-Risk slice commit/push: `f96bc92`.
Impact graph slice commit: `dc8147f`.
Integrated evaluation slice commit: `502a46b`.
Fulfilment evidence review slice commit: `6df4c98`.

## Human actions
Update HUMAN_ACTIONS.md when Supabase project creation, credentials, CLI login, migrations, hosting, AI provider key or sponsor access is needed.

## Blockers
- No Supabase project credentials have been provided.
- Live PostgreSQL/Storage and migrations have not been tested against a
  human-owned Supabase project.
- User authentication, shipment authorization and tenant isolation are not
  implemented; do not expose this API as a production multi-user service.
- No AI provider has been selected; deterministic mode must work without one.
- No deployment provider has been selected.
- Live PostgreSQL and private Supabase Storage cannot be claimed until the human project/CLI actions in `HUMAN_ACTIONS.md` are completed.

## Next action
Next backend phase: after the human creates/configures Supabase, apply both
migrations and run live synthetic upload/read/restart checks. Coordinate the
frontend handoff to contract 0.1.9; frontend status should acknowledge the
updated health and document-upload persistence behavior.

ACKNOWLEDGED: frontend React/Vite foundation commits `ada38e9` and `cf26b20`; local tests, build and lint passed.

HANDOFF: READY
Commit SHA: `3de755c`.
Feature completed: SQLAlchemy PostgreSQL repository, private Supabase Storage adapter, multi-record transactions, demo-mode selection and restart/API persistence tests.
Files changed: `backend/app/main.py`, `backend/app/models.py`, `backend/app/repository.py`, `backend/app/persistence.py`, `backend/app/storage.py`, `backend/tests/test_persistence.py`, `supabase/migrations/002_persistent_module_records.sql`, `docs/contracts/openapi.yaml`, `backend/.env.example`, `HUMAN_ACTIONS.md`, this status file.
Tests: `backend/.venv/Scripts/python.exe -m pytest backend/tests -q` — 45 passed; `npx --yes @apidevtools/swagger-cli validate docs/contracts/openapi.yaml` — valid.
API contract version: 0.1.9.
Next action required from other agent: acknowledge contract 0.1.9, confirm the frontend health/status and upload error behavior, and integrate the populated persistent workspace using the existing typed API client. Live Supabase use remains blocked on the human project and credentials.

## Supabase configured — 12 Dec 2026, ~19:26 IST

Supabase project https://olavvzgfxniofbyulslw.supabase.co was configured by
Muse in the Supabase dashboard (Aman approved). This supersedes the
"no Supabase project / bucket / migrations" blocker lines above; live backend
persistence is still unverified until the human step below is done.

- Private bucket `shipment-documents` created and verified private
  (Public bucket OFF). A pre-existing bucket named `shipment documents`
  (with a space) was left untouched.
- Migrations applied successfully in the SQL Editor, in order:
  `supabase/migrations/001_initial_export_sarthi.sql`, then
  `supabase/migrations/002_persistent_module_records.sql`.
- 11 tables verified in Table Editor, RLS enabled on all:
  `shipments`, `documents`, `source_references`, `extracted_facts`,
  `obligations`, `statutory_rules`, `financial_exposures`, `amendments`,
  `feasibility_plans`, `evaluations`, `audit_events`.

Remaining human step (Aman): copy the Session pooler `SUPABASE_DB_URL`
(dashboard Connect button) and `SUPABASE_SECRET_KEY`
(Settings > API Keys) into local `backend/.env` (gitignored), set
`DEMO_MODE=false`, restart the backend, and verify health plus
synthetic upload/read/restart persistence. Keys never go in the repo or chat.

## Workstream 3 — Regulatory and Financial Intelligence

Date: 2026-12-12
Role: Principal Trade Compliance and Financial Rules Engineer
Branch: `feature/tithi-finance`, based on requested start SHA `1e8b6bd`.

### Completed
- Added a source allowlist for DGFT, CBIC, RBI, ICEGATE, APEDA and MPEDA.
- Added versioned, review-gated Tithi rule records with publication/effective dates, explicit supersession, official-host validation, source excerpts, affected-shipment lookup and source-backed date replay explanations.
- A proposed or stale/disputed rule is not activated. An approved, explicit successor suppresses the superseded rule only from the successor's effective date; unapproved successors do not change applicability.
- Added typed Decimal penalty terms for daily percentage, fixed, tiered, quantity-shortfall and documentary clauses; grace periods, caps, multi-clause interaction, same-currency handling and source-quote verification.
- Added source/review-gated incentive schedule calculations, effective date/HS/destination/export-category checks, explicit scheme exclusions and non-stackable-by-default behavior.
- The only initial numerical schedule is the proposed RoDTEP Appendix 4R HS `03061610` row (2.2% FOB, capped at INR 69/kg, DTA scope, effective 2024-10-10 through 2026-12-31). No destination-specific rate is claimed. The 2026 continuation notice remains proposed because its effective-from interpretation needs human review. See `docs/coordination/workstreams/regulatory-finance.md`.
- Added migration 005, persistent regulatory-source/schedule/review audit coverage, and a 0.2.0 OpenAPI contract plus module contract fragment.
- Added a connected Regulatory Finance frontend module for date replay, source/rule review, notification metadata entry, explicit buyer clause terms and incentive schedule review/calculation. React collects inputs and renders backend decisions; it does not calculate amounts.
- Notification entry is structured metadata and an excerpt; no fetch/OCR/document-parser importer is implemented. Reviewer IDs are caller-supplied and unauthenticated.

### Files and packages
- Backend: `backend/app/domain/tithi.py`, `backend/app/main.py`, `backend/app/models.py`, `backend/app/persistence.py`, `backend/app/repository.py`, `backend/app/modules/regulatory_finance/`, `backend/tests/modules/regulatory_finance/`, `backend/tests/test_persistence.py`.
- Contract/data/docs: `docs/contracts/openapi.yaml`, `docs/contracts/modules/regulatory-finance.yaml`, `docs/coordination/workstreams/regulatory-finance.md`, `supabase/migrations/005_tithi_finance.sql`.
- Frontend workstream module: `frontend/src/modules/regulatory-finance/`, `frontend/src/api/client.ts`, corresponding client tests, `frontend/src/App.tsx`, `frontend/src/App.test.tsx`, and `frontend/src/index.css`. Frontend status remains owned by the frontend agent.
- No dependencies or lockfiles changed.

### Verification
- `backend`: `python -m pytest tests -q` — 58 passed.
- `frontend`: `npm test -- --run` — 13 passed; `npm run build` and `npm run lint` passed.
- `npx --yes @apidevtools/swagger-cli validate docs/contracts/openapi.yaml` — valid.
- Same validator on `docs/contracts/modules/regulatory-finance.yaml` — valid.
- `git diff --check` — passed.
- SQLite persistence tests validate adapter restart and review audit events only; migration 005 has not been applied to a live Supabase project in this workstream.

### Contract and handoff
- API contract: OpenAPI 3.1.0 / 0.2.0; health reports API version 0.2.0.
- Feature commit SHA: `490aa11` (`feat(regulatory-finance): add reviewed Tithi and incentive workflows`), pushed to `origin/feature/tithi-finance`.
- Handoff/status commit SHA: `6283d96`, pushed to `origin/feature/tithi-finance`.
- `git fetch origin` completed. `origin/Working-branch` has six commits ahead of the pinned start SHA; no remote `feature/tithi-finance` ref was listed. No pull was attempted because this branch is intentionally pinned to the requested older feature baseline and the worktree contains uncommitted changes.
- User-owned `.vscode/settings.json`, `supabase/config.toml` and `supabase/functions/` changes were not edited or staged.
- Exact next handoff: frontend owner should pull/inspect the feature integration and update frontend status; a human reviewer must validate the initial DGFT interpretation before activation. Apply migration 005 to Supabase only after confirming the target project and migration sequence.

HANDOFF: READY
Commit SHA: `490aa11` (feature), followed by handoff/status commit `6283d96`; both pushed to `origin/feature/tithi-finance`.
Feature completed: Review-gated Tithi rule import/versioning/replay, sourced Decimal penalty and incentive ledger, migration 005, OpenAPI 0.2.0 and connected Regulatory Finance UI.
Files changed: backend domain/API/models/persistence/tests, migration 005, root and module OpenAPI contracts, workstream handoff and the isolated frontend Regulatory Finance module/client integration.
Tests: backend 58 passed; frontend 13 passed; frontend build and lint passed; both OpenAPI files validated; `git diff --check` passed.
API contract version: 0.2.0.
Next action required from other agent: pull this feature branch, verify the connected UI against the demo API and update frontend-status.md; do not activate the seeded RoDTEP records until a human confirms the legal interpretation and source excerpt.
