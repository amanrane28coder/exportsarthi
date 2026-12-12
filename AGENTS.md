# AGENTS.md — ExportSarthi Engineering Constitution

Read this before changing code. It is the repository-wide contract for human and AI contributors.

## 1. Product and mission

**Product:** ExportSarthi — Export Fulfilment Intelligence System  
**Team:** Team Void  
**Track:** XportPRO-sponsored Problem Statement 2  
**Core question:** "Is this shipment ready to file, and if not, what is missing?"

The six committed modules are:

1. **Vachan — Buyer Obligation Compiler:** convert buyer instructions into source-backed, dated, testable obligations.
2. **Amendment Intelligence:** resolve PO/email/specification revisions and show what changed, what remains active and what requires human confirmation.
3. **Promise-to-Physical Feasibility:** connect buyer promises to supplier procurement, production, testing, packing and logistics deadlines.
4. **Tithi — Statutory Rule Replay:** evaluate effective-dated statutory rules as of the relevant event date and replay affected shipments when rules change.
5. **Money-at-Risk Ledger:** calculate supported contractual exposure and show unpriced risks and verified incentive information separately.
6. **Shipment Impact Graph:** expose real dependencies between obligations, documents, suppliers, milestones, rules and financial consequences.

Do not rebrand ExportSarthi or drift into PS1. Vachan and Tithi are module names, not replacements for the ExportSarthi identity.

**Sponsor positioning:** XportPRO is the export-management/document system. ExportSarthi is the evidence-backed pre-flight decision layer checking whether documents and physical fulfilment satisfy buyer obligations and applicable rules. Do not claim undocumented XportPRO capabilities or invent an API.

## 2. Locked stack for this branch

| Layer | Required technology | Owner |
|---|---|---|
| Frontend | React + Vite + TypeScript | Frontend agent |
| API/backend | Python + FastAPI + Pydantic | Backend agent |
| Database | Supabase managed PostgreSQL | Backend agent |
| Original document storage | Private Supabase Storage bucket | Backend agent |
| API contract | OpenAPI 3.1 YAML | Backend agent |
| AI extraction | Optional provider adapter; provider not selected | Backend agent |
| Final decisions | Deterministic Python domain engine | Backend agent |

The original index.html is the Round 1 prototype and a source of existing business rules. Preserve it as a legacy/reference implementation until rules are characterized and ported with tests. Do not delete it merely because React is introduced.

A previous Node/Fastify + SQLite experiment was reported on main, but it is not present in the inspected Working-branch tree. Do not assume it is integrated or build a second Node backend. Node is used for the Vite toolchain only; the target API backend is Python/FastAPI.

### One decision authority

The Python backend becomes the single authoritative engine for final shipment evaluation. Port useful rules from the legacy JavaScript prototype with characterization/parity tests. Do not keep two independently maintained compliance engines. Do not silently discard legacy rules or citations.

The frontend renders backend decisions. It must not reimplement legal eligibility, statutory rules, penalty calculations or final readiness.

### Data flow

Documents and shipment inputs → parsers/extraction proposals → evidence verification → human confirmation → canonical shipment record → deterministic domain modules → one aggregated shipment evaluation → frontend workspace/export.

AI is replaceable. The product must keep deterministic demo and evaluation paths when no AI key is configured.

## 3. Non-negotiable principles

1. AI proposes; evidence verifies; deterministic code decides.
2. Every extracted fact/finding retains source document and available page, line, character or bounding-box reference.
3. A proposed quotation must be checked against original extracted source text. Never accept invented quotations.
4. Unknown evidence is UNVERIFIABLE; never convert missing evidence into green.
5. Distinguish applicability from satisfaction: applies_if is not satisfied_if.
6. Ambiguous buyer instructions and amendment relationships require human review. Latest timestamp alone does not prove legal precedence.
7. Original documents are immutable. Corrections create reviewed values/events; do not overwrite source evidence.
8. Financial arithmetic uses decimal-safe calculations and preserves currency and formula.
9. A buyer penalty is priced only when the clause provides enough explicit terms. Otherwise mark UNPRICED_RISK.
10. Statutory rules require source URL, notification/reference, effective dates and verification date. Do not fabricate rules, rates or updates.
11. Label synthetic data and planning assumptions. Do not claim customer-validated savings or production accuracy without evidence.
12. One canonical shipment schema and one final evaluation response power all modules.

## 4. Preferred repository structure

~~~text
frontend/                 React + Vite + TypeScript
backend/                  FastAPI application and domain services
supabase/migrations/      Versioned SQL migrations
docs/contracts/           Authoritative OpenAPI contract
docs/agents/              Frontend/backend prompts
docs/coordination/        Agent status logs
AGENTS.md                 Engineering constitution
TEAM_SYNC.md              Shared coordination board
HUMAN_ACTIONS.md          Human-only setup, keys and deployment
index.html                Legacy Round 1 prototype
~~~

Inspect before creating folders; adapt to existing structure without destructive rewrites.

## 5. Feature requirements

### Vachan
Extract candidate obligations from PO, email, specification and buyer sources. Support quantity, price, currency, Incoterm, delivery, packaging, marking, certificates, shipment restrictions and documentary conditions. Store source quotation, document reference, applicability predicate, satisfaction predicate, severity, effective period, evidence requirements and review status. Confirmation states: PROPOSED, CONFIRMED, REJECTED, SUPERSEDED. Fulfilment states: SATISFIED, UNSATISFIED, UNVERIFIABLE. Only confirmed obligations are treated as confirmed buyer requirements.

### Amendment Intelligence
Preserve the full version chain and timestamps. Detect candidate changed fields and supersession. Do not equate newest timestamp with binding instruction. Conflicts or unclear authority remain NEEDS_REVIEW. A confirmed amendment triggers targeted re-evaluation of obligations, documents, dependencies, exposure and readiness.

### Promise-to-Physical Feasibility
Model supplier, material, production, QC/testing, certificates, packing, transport and shipment cut-offs as dependencies. Support backward scheduling from user-provided deadlines. Every duration is labelled VERIFIED, TYPICAL, USER_INPUT or UNVERIFIABLE. Never invent booked vessel schedules, carrier cut-offs, freight rates or supplier commitments. Report critical path, slack and infeasible milestones.

### Tithi
Rule schema includes rule ID, source URL, notification reference, jurisdiction, applicability, HS scope, effective-from/to and verified-on date. Evaluate using an explicit legally relevant event date. Support historical replay. Stale or disputed sources remain flagged.

### Money-at-Risk
Separate CONFIRMED_EXPOSURE, UNPRICED_RISK, UNVERIFIED_INCENTIVE and VERIFIED_INCENTIVE. Every amount includes currency, source clause/rule, base, formula, result and evidence. Never infer a statutory rate or buyer penalty.

### Shipment Impact Graph
Nodes and edges come from real canonical data/dependencies. A confirmed change identifies impacted nodes, recomputes relevant evaluations and returns changed findings. Prevent cycles and bound traversal.

## 6. Ownership

Frontend agent owns frontend application, frontend dependencies/tests and docs/coordination/frontend-status.md.

Backend agent owns backend application, Supabase migrations, backend dependencies/tests, docs/contracts/openapi.yaml and docs/coordination/backend-status.md.

Team lead owns AGENTS.md, TEAM_SYNC.md and HUMAN_ACTIONS.md, plus final stack/provider/deployment decisions.

Neither agent edits the other agent's status log or implementation area. Backend owns the API contract. Frontend consumes the committed contract.

## 7. Open-source references

Inspect relevant upstream projects before implementing large features. Use references, not blind copies.

Frontend:
- React Flow / XYFlow: https://github.com/xyflow/xyflow — interactive node/edge graph. Verify exact example/code licence.
- shadcn/ui: https://github.com/shadcn-ui/ui — accessible component patterns.
- TanStack Query: https://github.com/TanStack/query — server-state patterns.
- React Hook Form: https://github.com/react-hook-form/react-hook-form — structured review forms.

Backend/document intelligence:
- Docling: https://github.com/docling-project/docling — PDF/layout/table extraction.
- docTR: https://github.com/mindee/doctr — OCR and scanned-document layout.
- Invoice2data: https://github.com/invoice-x/invoice2data — repeat-layout invoice templates.
- Instructor: https://github.com/567-labs/instructor — schema-constrained extraction patterns.
- Nomenclator: https://github.com/talmago/nomenclator — HS retrieval; not India's full 8-digit ITC-HS.
- Trade Pipeline Skill: https://github.com/Dangooy/trade-pipeline-skill — canonical trade-order patterns.
- Prowide Core: https://github.com/prowide/prowide-core — SWIFT reference if LC scope is later approved.
- Harmonized System: https://github.com/datasets/harmonized-system — global HS hierarchy, not an Indian statutory schedule.

Before copying code, inspect current LICENSE, dependencies, activity and exact files. Never copy unlicensed, proprietary, unclear or incompatible copyleft code. Record attribution and licence obligations. Do not claim an integration exists merely because a repository was inspected.

## 8. API and integration

Authoritative contract: docs/contracts/openapi.yaml. Backend owns it. Breaking changes must be committed and described in backend status before frontend integration. Frontend uses one typed API client and the committed contract. Mocks must be labelled and isolated. Backend is authoritative for evaluation timestamps, statuses and amounts.

## 9. Supabase security

- Supabase PostgreSQL is the database; Supabase Storage holds originals in a private bucket.
- Never expose Supabase secret/service-role keys in the browser or VITE variables; they bypass RLS.
- Frontend calls FastAPI for business data. Do not connect UI components directly to privileged tables.
- If Supabase Auth/publishable keys are used in the browser, enable and test RLS policies for all exposed tables and buckets.
- Never commit credentials, database URLs, tokens or customer documents.
- Use .env.example for placeholders and ignored local env files for real values.
- Do not claim production privacy/security until authentication, authorisation, RLS, storage policy, retention and deployment have been reviewed.

## 10. AI provider

Provider is not selected; default AI_PROVIDER=none. Build provider interfaces so a model can be changed without changing domain logic. AI output is untrusted proposal data and must pass schema, source-span and human review. AI keys are backend-only. Tests and deterministic demo must work without a key. Record every newly required key in HUMAN_ACTIONS.md and the appropriate .env.example.

## 11. Git and same-branch protocol

Active branch: Working-branch. Never push to main.

Use separate local clones of the same repository and the same remote branch.

Before each phase:
1. Read AGENTS.md, TEAM_SYNC.md, HUMAN_ACTIONS.md, both status files and current OpenAPI.
2. Run git status --short and confirm current branch.
3. Fetch and fast-forward/rebase to origin/Working-branch.
4. Read latest commit and the other agent's latest status.

After each meaningful phase:
1. Test and inspect diff.
2. Stage only files you own.
3. Commit with a clear message.
4. Fetch/rebase if remote advanced; never force-push.
5. Push to Working-branch.
6. Update your own status with commit SHA, tests, files, packages, blockers and next handoff.

If pushes collide, fetch and rebase your own commit; never reset away another agent's work. If a conflict touches the other agent's files or a shared contract, stop and report it.

Markdown handoffs are commit-based, not live messaging. An agent sees updates only after fetching/pulling. Re-read coordination files at every phase boundary.

## 12. Quality and tests

Characterize legacy gate behaviour before replacing it. Add parity/regression tests for ported rules. Test monetary/date logic, evidence handling, amendments, scheduling, Tithi replay, graph traversal, API, persistence and frontend integration. Include clean shipments to measure false positives. Never remove tests to pass a build. A feature is complete only when its UI/API/domain/data flow works together.

## 13. Human-only actions

Check HUMAN_ACTIONS.md before requesting a key, project, deployment or external integration. Agents may write code, tests, migrations and deploy manifests. Humans must create/approve paid accounts, complete login/MFA/CAPTCHA/terms/payment, provide secrets in private settings, authorise real data, obtain sponsor credentials and approve legal interpretations. Record exact human steps; never ask for secrets in public Markdown or chat.

## Final engineering principle

**AI proposes. Evidence verifies. Deterministic computation decides. Human review resolves ambiguity.**


## 15. Continuous same-branch collaboration protocol

Both agents work from separate local clones of the same remote branch: `origin/Working-branch`. Never have both agents edit one local working directory at the same time.

### Remote update visibility
- Enable VS Code Git auto-fetch. It updates remote-tracking refs only; it does NOT merge changes into the checked-out files.
- Recommended workspace settings are in `.vscode/settings.json`: `git.autofetch=true`, `git.autofetchPeriod=120`.
- At every safe checkpoint, explicitly fetch and pull/rebase before reading the other agent's new code. A fetched commit is not yet in the working tree.

### Required refresh cadence
1. Before starting a new task or phase.
2. After the other agent announces a handoff in its status log.
3. Before editing any shared contract, data schema, config or integration file.
4. Before each push.
5. Whenever waiting for an API/dependency that the other agent may have completed.
6. During active work, check the Source Control incoming/outgoing count; auto-fetch should refresh the remote reference about every 120 seconds.

Do not pull in the middle of uncommitted edits. First finish and commit a coherent safe checkpoint, or preserve the work carefully before synchronising.

### Safe checkpoint commands
```powershell
git status --short --branch
git fetch origin
git log --oneline --left-right HEAD...origin/Working-branch
```

If the working tree is clean and remote commits are incoming:
```powershell
git pull --rebase origin Working-branch
```

Before pushing your own committed work:
```powershell
git fetch origin
git rebase origin/Working-branch
git push origin Working-branch
```

If push is rejected, do not force-push. Fetch, rebase your own commit and push again. If conflicts touch the other agent's owned files or OpenAPI, stop and coordinate using the status logs.

### Handoff format
At the end of each coherent slice, the sending agent must push code and update its own status file with:
- `HANDOFF: READY` or `HANDOFF: BLOCKED`
- commit SHA
- files and capability now available
- tests actually run and results
- API/schema version
- exact next action requested from the other agent

The receiving agent must pull the SHA, verify the implementation/tests, then write `ACKNOWLEDGED` and its next action in its own status file. A status-file claim is not proof until the commit and code are fetched and inspected.

### Commit granularity
Commit each tested vertical slice (for example Vachan API + tests, then Vachan UI integration). Do not push every keystroke or every file. Do not push knowingly broken/incomplete API contract changes. Small green commits reduce same-branch collisions.

### Scope isolation
- Frontend agent: `frontend/**`, frontend tests/lockfile and frontend status.
- Backend agent: `backend/**`, `supabase/**`, OpenAPI, backend tests/lockfile and backend status.
- Only the team lead changes `AGENTS.md`, `TEAM_SYNC.md` and `HUMAN_ACTIONS.md`.
- Never edit the other agent's status file.


## Automatic local update watcher

The repository includes `scripts/sync-working-branch.ps1` and a VS Code task named **ExportSarthi: Auto-sync Working-branch**.

Run it separately in each teammate's local clone using **Terminal → Run Task → ExportSarthi: Auto-sync Working-branch**. It fetches every 30 seconds and automatically fast-forwards local files when:
- the current branch is exactly `Working-branch`;
- the local working tree is clean (no saved edits or untracked files);
- the local branch is behind the remote and has no unpushed local commits;
- the remote can be applied as a fast-forward.

A pushed frontend commit is then downloaded into the backend agent's local repository; a pushed backend commit is downloaded into the frontend agent's local repository. Each local clone contains the complete repository.

**Safety:** if there are local edits, untracked files, unpushed commits, divergence or a pause sentinel, the watcher fetches but does not overwrite local files. Once the agent commits/pushes its own slice and the tree is clean, incoming peer commits can be fast-forwarded.

Pause auto-pull before editing shared files:
```powershell
$pause = git rev-parse --git-path exportsarthi-sync.pause
New-Item -ItemType File -Path $pause -Force
```

Resume:
```powershell
$pause = git rev-parse --git-path exportsarthi-sync.pause
Remove-Item -LiteralPath $pause -ErrorAction SilentlyContinue
```

The pause file is inside Git metadata and is never committed.

Run one sync check:
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\\scripts\\sync-working-branch.ps1 -Once
```

Stop the continuous watcher with Ctrl+C in its dedicated task terminal.

Automatic pull updates files on disk but cannot refresh the AI agent's model context or force it to inspect files. Re-read the peer's status log and inspect the updated commit at phase boundaries. Never run both agents in the same local clone.
