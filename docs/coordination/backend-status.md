# Backend Agent Status

Status at stack/coordination reset: **the previous Node/Fastify experiment is not the active target implementation**.

- Role: Backend and Intelligence Principal Engineer.
- Active branch: Working-branch.
- Target stack: Python + FastAPI + Pydantic; Supabase PostgreSQL and private Supabase Storage.
- Owned paths: backend application, supabase migrations, docs/contracts/openapi.yaml, backend tests/lockfiles and this file.

## Previous backend clarification
A prior Copilot report describes Node/Fastify + SQLite work on main in commits b1cb7a3, 0877100 and d083b76. Subsequent commits restored main to an earlier state. The inspected Working-branch tree does not contain that Node backend or API contract. Do not build on it as the production backend. Reuse domain ideas only after inspection and deliberate implementation in Python.

## Current phase
PHASE 8 — Integrated readiness and source-grounded fulfilment review.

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

Completed in this phase:
- FastAPI/Pydantic application scaffold.
- Canonical shipment and evidence/evaluation Pydantic models.
- Characterization tests for the legacy index.html gate.
- Legacy gate port preserving IEC, AD Code, GST LUT/IGST, RCMC and destination/product checks.
- Health, shipment create/read/update/list/workspace, evaluate and document/upload/Vachan-list endpoints.
- Exact-quotation Vachan proposal helper; proposals remain proposed and unverifiable until human confirmation.
- In-memory repository/test adapter; no claim of Supabase production persistence.
- Initial Supabase PostgreSQL migration with canonical tables and RLS enabled.
- Private `shipment-documents` Storage remains blocked on human project/bucket setup.
- Vachan extraction now consumes uploaded UTF-8 TXT/CSV/EML bytes in the clearly
  labelled in-memory demo adapter, verifies exact sentence quotes and character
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
- `backend/.venv/Scripts/python.exe -m pytest -q`
- Result: 35 passed after all six module slices, integrated evaluation and
  source-grounded fulfilment review.
- `npx --yes @apidevtools/swagger-cli validate docs/contracts/openapi.yaml`
- Result: valid OpenAPI 3.1 document.
- Verified pulled frontend commits `ada38e9` and `cf26b20`:
  `npm test -- --run` (1 passed), `npm run build`, and `npm run lint` passed.

## API/schema
Backend owns docs/contracts/openapi.yaml.
Contract version: 0.1.8.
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
Tithi and exposure outcomes. Verified incentive data, evidence-verification
for automated semantics, authenticated reviewer identity, verified incentive
data, remote persistence and frontend integration remain outstanding. The
human review API verifies evidence quotations/spans but does not infer whether
the evidence semantically satisfies an obligation.

## Supabase decision still required
Use Supabase PostgreSQL as managed database and private Supabase Storage for originals. Decide and document one primary DB access path: direct PostgreSQL/SQLAlchemy via SUPABASE_DB_URL or Supabase client API. Do not create two competing persistence stacks.

## Latest commit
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
- No AI provider has been selected; deterministic mode must work without one.
- No deployment provider has been selected.
- Live PostgreSQL and private Supabase Storage cannot be claimed until the human project/CLI actions in `HUMAN_ACTIONS.md` are completed.

## Next action
Next backend phase: implement and test the production Supabase PostgreSQL and
private Storage adapters after human project setup, credentials and policy
review are complete. Coordinate frontend integration of contract 0.1.8 first.

ACKNOWLEDGED: frontend React/Vite foundation commits `ada38e9` and `cf26b20`; local tests, build and lint passed.

ACKNOWLEDGED: frontend React/Vite foundation commits `ada38e9` and `cf26b20`; local tests, build and lint passed.

HANDOFF: READY after fulfilment review push
Commit SHA: `6df4c98` (implementation; status handoff follows)
Feature completed: authoritative aggregate plus exact-source human fulfilment review, append-only review history and evidence-to-obligation graph links.
Files changed: `backend/app/main.py`, `backend/app/models.py`, `backend/app/repository.py`, `backend/app/domain/impact_graph.py`, `backend/tests/test_api.py`, `docs/contracts/openapi.yaml`, this status file.
Tests: `backend/.venv/Scripts/python.exe -m pytest -q` — 35 passed; `npx --yes @apidevtools/swagger-cli validate docs/contracts/openapi.yaml` — valid.
API contract version: 0.1.8.
Next action required from other agent: consume `/obligations/{obligation_id}/fulfilment-review`, render its evidence/review history, submit dated evaluation requests and display populated workspace findings/graph. The endpoint verifies source quotation, while a human reviewer remains responsible for the satisfaction judgment.
