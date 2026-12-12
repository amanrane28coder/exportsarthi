# Backend Agent Status

Status at stack/coordination reset: **the previous Node/Fastify experiment is not the active target implementation**.

- Role: Backend and Intelligence Principal Engineer.
- Active branch: Working-branch.
- Target stack: Python + FastAPI + Pydantic; Supabase PostgreSQL and private Supabase Storage.
- Owned paths: backend application, supabase migrations, docs/contracts/openapi.yaml, backend tests/lockfiles and this file.

## Previous backend clarification
A prior Copilot report describes Node/Fastify + SQLite work on main in commits b1cb7a3, 0877100 and d083b76. Subsequent commits restored main to an earlier state. The inspected Working-branch tree does not contain that Node backend or API contract. Do not build on it as the production backend. Reuse domain ideas only after inspection and deliberate implementation in Python.

## Current phase
PHASE 2 — Vachan source-grounded proposal and review flow.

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
- Result: 10 passed after Vachan upload/extraction/review flow.
- `npx --yes @apidevtools/swagger-cli validate docs/contracts/openapi.yaml`
- Result: valid OpenAPI 3.1 document.

## API/schema
Backend owns docs/contracts/openapi.yaml.
Contract version: 0.1.2.
Current capability: health, canonical shipment CRUD/list/workspace,
deterministic evaluation, document upload metadata, Vachan candidate creation
from supported text uploads, exact source spans, and human confirm/reject.
Tithi replay, amendment resolution implementation, scheduling, financial
calculations and real graph traversal remain to be completed.

## Supabase decision still required
Use Supabase PostgreSQL as managed database and private Supabase Storage for originals. Decide and document one primary DB access path: direct PostgreSQL/SQLAlchemy via SUPABASE_DB_URL or Supabase client API. Do not create two competing persistence stacks.

## Latest commit
Documentation reset commit: `7a6f1af`.
Implementation commit/push: `2f362c1`, `348b11a` pushed to `Working-branch`.
Vachan slice commit/push: `eba2e1a`.

## Human actions
Update HUMAN_ACTIONS.md when Supabase project creation, credentials, CLI login, migrations, hosting, AI provider key or sponsor access is needed.

## Blockers
- No Supabase project credentials have been provided.
- No AI provider has been selected; deterministic mode must work without one.
- No deployment provider has been selected.
- Live PostgreSQL and private Supabase Storage cannot be claimed until the human project/CLI actions in `HUMAN_ACTIONS.md` are completed.

## Next action
Next backend phase: implement and test the Amendment Intelligence vertical
slice, then continue with feasibility and the remaining modules. Supabase live
persistence remains blocked until human project credentials and review are
available; retain the explicit demo adapter meanwhile.

HANDOFF: READY
Commit SHA: `eba2e1a`
Feature completed: TXT/CSV/EML upload bytes in demo memory adapter; source-exact, character-spanned proposed obligations; idempotent extraction; confirm/reject decision endpoint.
Files changed: `backend/app/domain/vachan.py`, `backend/app/main.py`, `backend/app/repository.py`, `backend/tests/test_api.py`, `backend/tests/test_legacy_gate.py`, this status file.
Tests: `backend/.venv/Scripts/python.exe -m pytest -q` — 10 passed.
API contract version: 0.1.2 (no breaking contract changes).
Next action required from other agent: frontend may integrate the current shipment document upload, extraction, obligation list, and decision routes; PDF extraction remains explicitly unsupported.
