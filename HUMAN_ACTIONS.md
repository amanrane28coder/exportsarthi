# HUMAN_ACTIONS.md — Human Setup, Keys, Approvals and Deployment

Purpose: agents must keep this file current whenever progress requires a human login, project creation, secret, approval, legal decision or deployment.

**Never paste actual secrets into this file.** Record only whether a secret has been configured and where. Actual values belong in ignored local env files or a deployment provider's secret manager.

Status values: NOT_STARTED, READY_FOR_HUMAN, DONE, BLOCKED, NOT_REQUIRED.

## A. API keys and credentials

| Variable / credential | Required? | Used by | Human action | Status |
|---|---|---|---|---|
| SUPABASE_URL | Required when `DEMO_MODE=false` | FastAPI backend | Copy the project URL into ignored `backend/.env` or backend deployment secrets | DONE (configured locally) |
| SUPABASE_DB_URL | Required when `DEMO_MODE=false` | FastAPI + SQLAlchemy | Copy the PostgreSQL Session pooler URI from Supabase Connect (URL-encode any `@` in password as `%40`); current local `backend/.env` value fails `getaddrinfo` | READY_FOR_HUMAN |
| SUPABASE_SECRET_KEY or SUPABASE_SERVICE_ROLE_KEY | One required when `DEMO_MODE=false` | FastAPI Storage adapter only | Configure one server-side key in `backend/.env` or backend deployment secrets; never expose it in browser code | DONE (Storage bucket check passed) |
| AI_PROVIDER_API_KEY | OPTIONAL; no key required for deterministic engine/fixture demo | FastAPI only | Hosted NVIDIA key configured in `backend/.env`; note `AI_MODEL=nvidia/nemotron-3-nano-30b-a3b` is EOL (`410 Gone` as of `2026-09-01`), update `AI_MODEL` to an active model (e.g. `nvidia/nemotron-3.5-lightning-30b-a3b`) for live LLM calls | READY_FOR_HUMAN |
| OCR vendor key | OPTIONAL; local Docling/docTR may not need a hosted key | Backend only | Approve paid OCR vendor only if required | NOT_REQUIRED |
| VITE_API_BASE_URL | Required for deployed frontend | React/Vite public config | Set to deployed FastAPI URL | NOT_STARTED |
| VITE_SUPABASE_URL + VITE_SUPABASE_PUBLISHABLE_KEY | OPTIONAL; only if Supabase Auth is intentionally enabled in browser | Frontend | Enable Auth and configure RLS; publishable key is public but still needs correct policies | NOT_REQUIRED until Auth selected |

### Key safety
- Never commit .env, .env.local, database URLs/passwords, tokens, JWT secrets, Supabase secret/service-role keys, AI keys or customer documents.
- Never put a Supabase secret/service-role key in a VITE variable, React code, browser storage or public build. Supabase documents that secret/service-role keys bypass RLS and belong only on the backend.
- A publishable/legacy anon key is not a secret, but browser access requires correct RLS and least-privilege policies.
- AI is optional. If no provider key exists, extraction must have deterministic fixture/manual-review paths.
- If an agent discovers another required key, it must add its variable name/purpose here and to the relevant .env.example before asking the human.

## B. Supabase project setup

| Human action | Why human-only | Status |
|---|---|---|
| Create/select Supabase organisation/project | Account ownership, billing and region choice | DONE |
| Choose region and set database password | Private account decision/secret | DONE |
| Copy Project URL, Session pooler URI and one server-only key into ignored backend env | Private account configuration; see `backend/.env.example` (fix URL-encoding/Session pooler URI for `SUPABASE_DB_URL`) | READY_FOR_HUMAN |
| Create a private Storage bucket named `shipment-documents` | Supabase Dashboard → Storage → New bucket; leave Public bucket disabled | DONE |
| Review RLS and Storage policies | The app accesses data only through FastAPI; browser access to privileged tables/bucket is not supported | DONE |
| Apply database migrations in order | Review and run `supabase/migrations/001_initial_export_sarthi.sql`, then `002_persistent_module_records.sql`, in the Supabase SQL Editor | DONE |
| Test upload/read/delete permissions with synthetic files | Start FastAPI with `DEMO_MODE=false` and run `python -m app.supabase_smoke_test` after fixing `SUPABASE_DB_URL` | READY_FOR_HUMAN |

The backend uses direct PostgreSQL through SQLAlchemy (`SUPABASE_DB_URL`) as its single database access method. Supabase Storage uses the server-side Supabase SDK. Keep `DEMO_MODE=true` for the deterministic in-memory path; no credentials are needed in that mode. Live database and Storage behavior has not been verified against a human-owned project. Do not test with customer documents.

## C. AI provider selection

Phase 1 backend adapter supports hosted NVIDIA inference (`AI_PROVIDER=nvidia`) with deterministic fallback (`AI_PROVIDER=none`).

Operational notes from live verification on `2026-12-12`:
1. `AI_MODEL=nvidia/nemotron-3-nano-30b-a3b` returns `410 Gone` (`The model 'nvidia/nemotron-3-nano-30b-a3b' has reached its end of life on 2026-09-01T09:00:00Z`). Update `AI_MODEL` in ignored `backend/.env` to an active NIM model (e.g. `nvidia/nemotron-3.5-lightning-30b-a3b`).
2. `https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-parse/parse` currently returns `422 input rejected by content safety screening` on the upstream gateway; scanned PDF OCR depends on that upstream endpoint accepting image payloads.
3. Keep `AI_PROVIDER_API_KEY` backend-only in ignored `backend/.env` or backend deployment secrets. Deterministic extraction (`AI_PROVIDER=none`) remains fully functional for digital PDF, DOCX, XLSX, CSV, EML, and TXT without any key.

Status: READY_FOR_HUMAN (update `AI_MODEL` in `backend/.env` to an active model and re-verify live extraction).

## D. Deployment and external account actions

| Human action | Agent can prepare | Human must do | Status |
|---|---|---|---|
| Deploy React/Vite frontend | Build scripts, GitHub Actions/Vercel/Netlify config | Connect account/repo, set public env, approve deployment and verify URL | NOT_STARTED |
| Deploy FastAPI backend | Container/host config, health checks, CORS and commands | Select host, sign in, create service, set secrets, approve and verify | NOT_STARTED |
| Configure CORS and production API URL | Config template | Supply final URLs and set them in both environments | NOT_STARTED |
| Configure GitHub Actions secrets | Workflow YAML and variable names | Add secrets in repository/environment settings | NOT_STARTED |
| Deploy Supabase Edge Functions | Only if later justified; agent can write code/config | Authenticate CLI, set secrets, deploy and test | NOT_REQUIRED for current FastAPI architecture |
| Custom domain/DNS/SSL | Instructions and host configuration | Own registrar/DNS access and approve changes | NOT_STARTED |
| Production backups/retention | Recommended configuration | Choose retention/tier and accept possible billing | NOT_STARTED |

Deployment providers are not selected. Do not silently choose a paid platform.

## E. Sponsor and real-world data access

| Human action | Why approval needed | Status |
|---|---|---|
| Request XportPRO field list, import/export format and API documentation | Sponsor access | NOT_STARTED |
| Request XportPRO sandbox/API credentials, if available | Sponsor must grant credentials | NOT_STARTED |
| Obtain permission for anonymised POs, emails, invoices and shipment evidence | Confidential commercial data and consent | NOT_STARTED |
| Ask exporter/CHA to validate clauses and cut-offs | Domain validation | NOT_STARTED |
| Verify statutory rule interpretations against primary government sources or qualified reviewer | Legal/domain sign-off | NOT_STARTED |

## F. Open human decisions
- [ ] Confirm whether Supabase Auth is needed for hackathon or whether synthetic demo can run in restricted demo mode.
- [x] Primary DB access method: direct PostgreSQL via `SUPABASE_DB_URL` and SQLAlchemy.
- [x] Private Storage upload path: FastAPI-mediated upload to a private bucket.
- [ ] Select AI provider only if needed.
- [ ] Select frontend and backend hosting providers.
- [ ] Approve paid services, OCR vendors or model use.
- [ ] Approve real-document use and retention policy.
- [ ] Before production or multi-user use, implement and review user authentication, shipment-level authorization, tenant isolation, and retention/deletion policy. The current API is not authenticated and is not production-ready.

## G. Agent update protocol
When an agent encounters a human-only task:
1. Do not fake completion.
2. Add a row with exact setting/variable name, purpose and status.
3. State exact human steps, owner and related code/migration/commit.
4. Continue with safe local fixtures where possible.

This is a living handoff ledger. Check it at every phase boundary.
