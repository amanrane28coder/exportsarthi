# ExportSarthi — Post-Merge Execution Plan

**Purpose:** Give the frontend agent, backend agent and team lead one source of truth for the next build cycle after the initial implementation merge.

**Product constraint:** Keep ExportSarthi, PS2, the six agreed modules and the existing deterministic shipment-evaluation spine. Do not replace the product, rebuild XportPRO features, or stop development merely because live Supabase credentials are not yet configured.

## 1. Verified repository snapshot — 12 December 2026

- PR #2, **Working branch**, was merged into `main` at merge commit `481c0a8` on 12 December 2026 at 17:57 IST.
- The merged PR head was `e30189b`. The remote `Working-branch` reference was still at that head when this plan was prepared; `main` now points to `481c0a8`.
- The backend handoff reports OpenAPI implementation contract **0.1.9**, **45 backend tests passing**, and successful OpenAPI validation.
- The backend has a SQLAlchemy/PostgreSQL repository adapter, a private Supabase Storage adapter, an in-memory demo repository and migration files 001 and 002.
- The backend handoff explicitly says that persistence tests used a local SQLite-backed test adapter and fake Storage. **A real human-owned Supabase project has not yet been used to verify live PostgreSQL or Storage connectivity.**
- The frontend has a React/Vite workspace, typed API client, shipment context, document upload, Vachan review, amendment/exposure/graph summary views and an evaluation action. The frontend handoff's contract number and some blocker notes are stale at 0.1.8 and must be reconciled with backend contract 0.1.9.
- PR #2 is already merged. This document is a separate, documentation-only follow-up; it must not rewrite or revert the merged implementation.

Treat test counts and successful local checks above as the last recorded agent handoff, not as a fresh independent CI run.

## 2. The critical distinction: development is not blocked by Supabase

The lack of Supabase credentials blocks **live Supabase verification**, not ordinary development.

- `DEMO_MODE=true` must remain usable without Supabase credentials and without an AI key.
- Agents must continue building, testing and integrating in deterministic demo mode.
- Do not make live Supabase connectivity appear successful by using mock credentials.
- Do not call the in-memory demo repository durable persistence. Its records are not a substitute for a restart-persistence test against PostgreSQL.
- AI extraction is optional. No AI provider has been selected; do not stop or add a provider SDK merely to obtain a demo key.

## 3. Remaining work — prioritised

### P0 — Do these before declaring the merged product integrated

1. Bring both local clones up to date with the merged `main` and the active `Working-branch`. Inspect local changes before pulling. Do not reset, clean, force-push or overwrite teammate work.
2. Backend agent: keep OpenAPI 0.1.9 authoritative and run the backend regression suite and schema validation after every backend change.
3. Frontend agent: read the current OpenAPI contract and update `frontend/src/api/client.ts` and `frontend-status.md` to 0.1.9. The current `HealthResponse` type contains the database status but omits the backend's new `storage` status. Show database and Storage state separately in the UI.
4. Complete the six workflows as real user interactions, not just navigation cards or workspace counts:
   - Vachan: upload supported text, inspect exact source quote, confirm/reject a proposed obligation, review evidence.
   - Amendment Intelligence: show the timeline, inspect changed fields and require explicit human confirmation before supersession.
   - Promise-to-Physical Feasibility: allow users to create/edit task durations, deadlines and dependencies; display schedule, slack, critical path and unverifiable inputs.
   - Tithi: allow a dated replay request and clearly show when no verified statutory rules are available.
   - Money-at-Risk: allow a confirmed, source-backed penalty clause to be priced; missing terms must remain unpriced. Do not invent incentive amounts.
   - Shipment Impact Graph: display the actual backend graph and show impacted records after a confirmed change.
5. Connect the final readiness view to the latest backend evaluation. Keep blockers, warnings and unverifiable findings distinct. Never display green merely because a document was uploaded or a field was filled.
6. Run and record one complete synthetic shipment journey through the browser and API.

### P1 — Backend implementation work that does not require Supabase credentials

1. Preserve the existing PostgreSQL adapter, Storage adapter, transaction handling and in-memory demo adapter. Do not introduce a second production database path or production SQLite.
2. Check every route against OpenAPI 0.1.9 and the frontend client. Fix only demonstrated contract mismatches; update the contract before the frontend consumes a changed schema.
3. Improve document ingestion in a modular way. The current backend handoff says UTF-8 TXT/CSV/EML extraction is available; PDF uploads are accepted as metadata but a PDF text/layout adapter is not configured. Do not claim scanned PDF or Excel extraction works until it has been implemented and tested.
4. Implement a reliable text-PDF and spreadsheet adapter as separate, testable ingestion components. If a PDF is image-only or unsupported, return an explicit `needs_review` / `unverifiable` status rather than fabricated extraction. Keep OCR as an optional adapter and do not require a paid vendor key for the base demo.
5. Keep Vachan extraction as a proposal step: exact source quotation and spans must be preserved; a human must confirm an obligation. AI may propose structured clauses, but must not decide fulfilment or final readiness.
6. Tithi currently has no production rule seed data. Add only a small, curated ruleset backed by primary government/official sources, with notification reference, effective dates, scope, source URL and verification date. If a rule cannot be verified, leave it absent or disputed.
7. The Money-at-Risk module currently prices explicit buyer penalty clauses; verified incentive schedules are not yet seeded. Add incentive calculations only after a source-verified rate/eligibility dataset exists. Include effective dates and source references; otherwise mark the incentive as unverified.
8. Test graph construction and aggregate evaluation against records reloaded from the persistent repository, not only an in-memory shipment object.
9. Keep migration and Storage behaviour documented. Do not state that migrations or private Storage work against a live Supabase project until a human project has been configured and smoke-tested.

### P1 — Frontend implementation work

The frontend API client already declares methods for several features that are not yet used as interactive actions in `App.tsx`. Inspect current code before implementing; reuse the existing client and workspace models rather than rebuilding them.

1. Add typed client methods for backend operations that exist but are missing from the client, including feasibility plan updates and confirmed penalty-exposure creation.
2. Wire document extraction after upload where the backend supports it; show the backend's processing status and unsupported-format explanation.
3. Wire amendment resolution, feasibility GET/PUT, Tithi replay, exposure creation/listing, audit history and impact graph refresh.
4. Replace static module summaries with real forms, timelines, tables, graph interactions and result states where appropriate.
5. Add loading, empty, validation, conflict, unsupported-format, unavailable-storage and API error states.
6. Display source quotation and evidence references alongside every obligation finding. Never hide the source that supports a verdict.
7. Update `frontend-status.md` with the exact contract version, latest commit, tests, build/lint results, API routes actually integrated and remaining gaps.

### P2 — Human-owned Supabase setup and live verification

These actions require the project owner. They are already listed in `HUMAN_ACTIONS.md`; keep that file as the authoritative credential checklist.

1. Create/select the Supabase organisation and project; choose the region and database password.
2. Copy the project URL, PostgreSQL Session pooler URI and one server-only Storage key into the ignored local `backend/.env` or deployment secret manager. Never commit or paste actual credentials into GitHub.
3. Create the `shipment-documents` bucket and leave it **private**.
4. Review RLS and Storage policies. The current API has no user authentication, shipment-level authorisation or tenant isolation; do not expose it as a public multi-user production service.
5. Review and apply, in order, `supabase/migrations/001_initial_export_sarthi.sql` and `supabase/migrations/002_persistent_module_records.sql`.
6. Set `DEMO_MODE=false` only after all required values are configured. Run synthetic create/read/update, document upload/download, restart-persistence and health checks. The health response should report database and Storage as connected.
7. Record the test outcome in `HUMAN_ACTIONS.md` and `backend-status.md`. Do not use real customer documents for the first smoke test.

### P2 — Decisions and integrations that remain human-owned

- Decide whether Auth is needed for the hackathon demo. Before multi-user use, implement authentication, shipment-level access checks, tenant isolation and security review.
- Select frontend and backend hosting providers; configure CORS and `VITE_API_BASE_URL`.
- Select an AI provider only if there is a demonstrated need; no AI key is currently required for deterministic development.
- Approve any paid OCR/model service, customer-document use, retention/deletion policy or production backup plan.
- Ask XportPRO for field mappings, import/export formats, API/sandbox documentation and credentials if available. Do not invent an API integration.
- Obtain exporter/CHA review of buyer clauses, cut-offs and statutory interpretations.

## 4. Required agent handoffs

### Backend agent — next assignment

1. Fetch the latest branch and inspect the current frontend status and API contract.
2. Keep the app runnable in `DEMO_MODE=true` without credentials.
3. Reconcile and test the full OpenAPI 0.1.9 surface; update the backend status file with exact results.
4. Close demonstrated API gaps needed by the frontend; add typed request/response models and tests.
5. Implement/document the supported document-type matrix and continue the PDF/spreadsheet ingestion adapter without pretending unsupported scans were parsed.
6. Add only verified statutory/incentive reference data; keep unverified schedules empty.
7. Test persistent-repository graph/evaluation behaviour locally. When the human has configured Supabase, run the live smoke suite and record the real result.
8. Push small tested backend-owned commits and update `backend-status.md` with commit SHA, contract version, tests and exact frontend action.

### Frontend agent — next assignment

1. Fetch the latest branch and read the backend handoff and OpenAPI 0.1.9.
2. Fix the health type/UI for both database and Storage status.
3. Wire the six modules to real backend mutations and queries; do not duplicate business logic in React.
4. Add a real final-readiness evaluation display and make every result traceable to its backend finding/source.
5. Add integration/component tests for upload → extraction → human confirmation → workspace refresh → evaluation.
6. Run `npm ci`, `npm test -- --run`, `npm run build` and `npm run lint`.
7. Push small tested frontend-owned commits and update `frontend-status.md` with exact commit SHA, contract version, routes integrated and remaining gaps.

### Team lead — next assignment

1. Complete the human-owned steps in `HUMAN_ACTIONS.md` only when the team is ready to use a real Supabase project.
2. Keep the initial demo dataset synthetic and consistent across PO/email, supplier evidence, invoice and packing list.
3. Ask one exporter or CHA to validate the sample buyer obligations and logistics assumptions.
4. Review both agent handoffs and run the end-to-end acceptance checklist below before presenting.

## 5. End-to-end acceptance checklist

- [ ] Backend starts in deterministic demo mode without Supabase or AI credentials.
- [ ] Frontend connects to FastAPI and clearly shows API, database and Storage status.
- [ ] A shipment can be created, reopened and evaluated.
- [ ] A supported buyer text/email document uploads and is retrievable in the demo adapter.
- [ ] Vachan creates proposed obligations with exact source quotations and offsets.
- [ ] Human confirm/reject changes the stored obligation and refreshes the evaluation.
- [ ] An amendment is shown as a candidate; no previous obligation is superseded without explicit human resolution.
- [ ] A feasibility plan validates dependencies and shows schedule/slack/critical path; unknown duration remains unverifiable.
- [ ] Tithi replay uses dated rules with source citations, or explicitly reports that no verified rules are configured.
- [ ] Money-at-Risk computes only from a confirmed source-backed clause and explicit required inputs; incomplete terms remain unpriced.
- [ ] Shipment Impact Graph connects the current records and updates after a confirmed change.
- [ ] Final evaluation combines module findings without hiding blockers or unverifiable items.
- [ ] All backend and frontend automated tests, build and lint pass.
- [ ] With live Supabase configured, a synthetic shipment and private document survive an API restart; Storage remains private.
- [ ] No production/multi-user claim is made before authentication, authorisation, tenant isolation and security review.

## 6. Safe commands and collaboration rules

Use separate local clones for the two agents. Never run both agents in the same working directory.

Before syncing:
```powershell
git status --short --branch
git fetch origin
git log --oneline --left-right HEAD...origin/Working-branch
```

If the working tree is clean and incoming commits exist:
```powershell
git pull --rebase origin Working-branch
```

After PR #2 merged, check the latest refs before deciding whether `Working-branch` needs to fast-forward to `origin/main`. If the branch has new work or the histories diverge, do not force-push; coordinate and rebase deliberately.

Backend verification:
```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -q
npx --yes @apidevtools/swagger-cli validate docs\contracts\openapi.yaml
```

Frontend verification:
```powershell
cd frontend
npm ci
npm test -- --run
npm run build
npm run lint
```

Every agent must commit a coherent tested slice, fetch before pushing, rebase only when safe, push to the agreed working branch, and update only its own status file. A Markdown handoff is visible to the other agent only after it has been committed/pushed and fetched. Never force-push, reset hard or claim success without running the relevant check.

## 7. Definition of done for the next build cycle

The next build cycle is complete when:
1. The frontend's six modules are actual workflows, not only cards or read-only summaries.
2. The UI and backend agree on OpenAPI 0.1.9 or a subsequently versioned contract.
3. The complete synthetic shipment journey passes end to end in deterministic demo mode.
4. Backend/frontend tests and build checks are green and recorded in the two status files.
5. Supabase live persistence is either verified using the human-owned project, or clearly labelled not configured — never falsely reported as complete.
6. Unsupported document types, unverified rules, unpriced exposure and unauthenticated production access remain explicit rather than being silently treated as safe.

**Guiding rule:** Missing Supabase credentials are a human integration dependency, not a reason for either coding agent to stop. Continue in deterministic demo mode, keep the code testable, and make every remaining human action precise.
