# Backend Agent Status

Status at stack/coordination reset: **the previous Node/Fastify experiment is not the active target implementation**.

- Role: Backend and Intelligence Principal Engineer.
- Active branch: Working-branch.
- Target stack: Python + FastAPI + Pydantic; Supabase PostgreSQL and private Supabase Storage.
- Owned paths: backend application, supabase migrations, docs/contracts/openapi.yaml, backend tests/lockfiles and this file.

## Previous backend clarification
A prior Copilot report describes Node/Fastify + SQLite work on main in commits b1cb7a3, 0877100 and d083b76. Subsequent commits restored main to an earlier state. The inspected Working-branch tree does not contain that Node backend or API contract. Do not build on it as the production backend. Reuse domain ideas only after inspection and deliberate implementation in Python.

## Current phase
PHASE 5 — Tithi effective-dated rule replay.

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
- Result: 23 passed after Vachan, Amendment Intelligence, feasibility and Tithi flows.
- `npx --yes @apidevtools/swagger-cli validate docs/contracts/openapi.yaml`
- Result: valid OpenAPI 3.1 document.

## API/schema
Backend owns docs/contracts/openapi.yaml.
Contract version: 0.1.4.
Current capability: health, canonical shipment CRUD/list/workspace,
deterministic evaluation, document upload metadata, Vachan candidate creation
from supported text uploads, exact source spans, and human confirm/reject.
Amendment candidate timeline, ambiguity protection, explicit supersession
resolution and reevaluation are also implemented. Feasibility scheduling
supports explicit user planning inputs. Tithi date replay and source tracking
are implemented, but no real rule data is verified/seeded. Financial
calculations and real graph traversal remain to be completed.

## Supabase decision still required
Use Supabase PostgreSQL as managed database and private Supabase Storage for originals. Decide and document one primary DB access path: direct PostgreSQL/SQLAlchemy via SUPABASE_DB_URL or Supabase client API. Do not create two competing persistence stacks.

## Latest commit
Documentation reset commit: `7a6f1af`.
Implementation commit/push: `2f362c1`, `348b11a` pushed to `Working-branch`.
Vachan slice commit/push: `eba2e1a`.
Amendment slice commit/push: `7bc676f`.
Feasibility slice commit/push: `8119a87`.
Tithi slice commit/push: pending.

## Human actions
Update HUMAN_ACTIONS.md when Supabase project creation, credentials, CLI login, migrations, hosting, AI provider key or sponsor access is needed.

## Blockers
- No Supabase project credentials have been provided.
- No AI provider has been selected; deterministic mode must work without one.
- No deployment provider has been selected.
- Live PostgreSQL and private Supabase Storage cannot be claimed until the human project/CLI actions in `HUMAN_ACTIONS.md` are completed.

## Next action
Next backend phase: implement Money-at-Risk with Decimal arithmetic and
evidence-backed clause linkage, then build real graph nodes from canonical
records. Supabase live persistence remains blocked until human project
credentials and review are available; retain the explicit demo adapter meanwhile.

HANDOFF: READY after Tithi slice push
Commit SHA: pending
Feature completed: effective-dated, scope-aware Tithi replay with evidence abstention and source citations.
Files changed: `backend/app/domain/tithi.py`, `backend/app/models.py`, `backend/app/repository.py`, `backend/app/main.py`, `backend/tests/test_tithi.py`, `backend/tests/test_api.py`, OpenAPI 0.1.4, Supabase rule table migration, this status file.
Tests: `backend/.venv/Scripts/python.exe -m pytest -q` — 23 passed; contract validation passed.
API contract version: 0.1.4.
Next action required from other agent: frontend may integrate `POST /shipments/{shipment_id}/tithi/replay`; no active rule data is returned until a source-verified ruleset is configured.
