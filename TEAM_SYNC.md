# TEAM_SYNC.md — ExportSarthi Shared Engineering Board

## Project lock
- Product: ExportSarthi
- Team: Team Void
- Track: XportPRO-sponsored PS2
- Active branch: Working-branch
- Never push to main.
- Core question: Is this shipment ready to file, and if not, what is missing?

## Locked stack

| Layer | Technology | Owner |
|---|---|---|
| Frontend | React + Vite + TypeScript | Frontend agent |
| Backend | Python + FastAPI + Pydantic | Backend agent |
| Database | Supabase PostgreSQL | Backend agent |
| File storage | Private Supabase Storage | Backend agent |
| API contract | OpenAPI 3.1 | Backend agent |
| AI | Optional provider adapter, not selected | Backend agent |
| Decision authority | Deterministic backend engine | Backend agent |

Do not add Node/Fastify as a second API backend or SQLite as production storage. Node is used by the Vite toolchain only. The reported Node experiment is not the active Working-branch baseline.

## Six modules
1. Vachan — Buyer Obligation Compiler.
2. Amendment Intelligence.
3. Promise-to-Physical Feasibility.
4. Tithi — effective-dated statutory rules and replay.
5. Money-at-Risk Ledger.
6. Shipment Impact Graph.

One canonical shipment record and one aggregated evaluation power all modules.

## Ownership
Frontend: frontend application, UI components, frontend tests/lockfile, frontend-status.md.
Backend: backend application, Supabase migrations, backend tests/lockfile, OpenAPI, backend-status.md.
Team lead: AGENTS.md, TEAM_SYNC.md, HUMAN_ACTIONS.md, final stack/provider/deployment decisions.

Never edit the other agent's status log. Do not have both agents edit the same source file.

## API contract workflow
1. Backend commits the initial OpenAPI contract before frontend integration depends on it.
2. Frontend may build independent shell/components using clearly labelled fixtures while the contract is being drafted.
3. Frontend pulls the committed contract and integrates.
4. Backend owns contract changes and records them in its status log.
5. Breaking changes are communicated before frontend integration continues.

## Commit-based communication
Markdown is not live messaging. An agent sees an update only after the other agent commits/pushes and the receiving agent fetches/pulls.

At every phase boundary:
1. Read all coordination files.
2. Fetch and fast-forward/rebase origin/Working-branch.
3. Read the latest other-agent status and OpenAPI contract.
4. Do not assume unpushed work exists.

After a meaningful phase: test, inspect diff, stage only owned files, commit/push, update your own status with SHA, tests, packages, blockers and next handoff. If push is rejected, fetch/rebase; never force-push or destructive-reset.

Use separate local clones. Never run both agents in the same working directory.

## Required status fields
Date/time, agent/role, phase, last pulled commit, files changed, completed functionality, packages/versions/licences, tests/results, API contract version, commit SHA/push status, blockers and exact next handoff.

## Development phases and exit criteria

### Phase 0 — baseline and contract
Inspect branch, characterize legacy gate, define canonical shipment/document/evidence/obligation/evaluation schemas, commit OpenAPI. Exit: frontend can build an API client from committed contract.

### Phase 1 — foundations
React/Vite shell and API client; FastAPI app, Supabase adapters/migrations and health endpoint. Exit: frontend calls backend health; backend connects to configured Supabase or clearly labelled test mode.

### Phase 2 — Vachan
Source-backed obligation proposals, exact quote verification and human confirmation. Exit: seeded PO/email packet creates reviewable obligations.

### Phase 3 — Amendment Intelligence
Version chronology, candidate supersession, manual resolution and impacted obligations. Exit: confirmed amendment changes active requirements and triggers re-evaluation.

### Phase 4 — Promise-to-Physical
Dependency model, backward planning, slack and logistics impact. Exit: input change updates feasibility and affected milestones.

### Phase 5 — Tithi
Effective-dated rules and historical replay. Exit: two event dates explain different applicable rules from sourced fixtures.

### Phase 6 — Money-at-Risk
Decimal-safe penalty calculation, unpriced risk and verified incentive data. Exit: every amount has source, currency and reproducible formula.

### Phase 7 — Shipment Impact Graph
Real graph nodes/edges and affected-node recalculation. Exit: confirmed change updates graph and evaluation; no decorative-only graph.

### Phase 8 — integrated readiness
All six modules use the same canonical shipment and one final evaluation.

### Phase 9 — acceptance and release preparation
Unit/API/integration/E2E/security tests, human actions completed and deployment verified.

## Current state at documentation reset
- Inspected Working-branch contains legacy index.html, README.md, AGENTS.md and empty coordination status files.
- React/Vite, FastAPI, Supabase and OpenAPI were not present in the inspected branch tree.
- A Node/Fastify + SQLite experiment was reported on main but later main commits restored an earlier state; it is not the baseline here.
- Frontend agent has reportedly started locally; pushed implementation must be established by its next status update.

## Integration blockers
Record only confirmed blockers. Each needs an owner, required decision and resolution commit.


## Continuous collaboration — read this before every handoff

The agents use separate local clones but the same remote branch, `Working-branch`.

VS Code auto-fetch is enabled in `.vscode/settings.json` every 120 seconds. **Auto-fetch only updates remote-tracking references. It does not update local files.** Each agent must explicitly pull/rebase at safe checkpoints.

Refresh at:
- start of every task/phase;
- after the other agent marks HANDOFF READY;
- before editing OpenAPI/shared schemas;
- before every push;
- while waiting on another agent's dependency.

Safe refresh:
```powershell
git status --short --branch
git fetch origin
git log --oneline --left-right HEAD...origin/Working-branch
```

When the working tree is clean:
```powershell
git pull --rebase origin Working-branch
```

Before pushing:
```powershell
git fetch origin
git rebase origin/Working-branch
git push origin Working-branch
```

Never pull over uncommitted edits, force-push or destructive-reset. If push is rejected, fetch/rebase your own commit. Stop on conflicts in the other agent's files or OpenAPI.

### Handoff protocol
The sender pushes a tested coherent slice, then records `HANDOFF: READY`, SHA, files, tests, API contract version and exact receiver action in its own status log. The receiver pulls that SHA, verifies it, then records `ACKNOWLEDGED` in its own status log. Markdown handoffs are committed updates, not instant messages.

### What "continuous" means
Work in short tested vertical slices and synchronise at safe boundaries. Do not run a blind auto-pull loop while files are being edited: it can overwrite/conflict with local work. VS Code's periodic auto-fetch is safe; explicit pull/rebase is the integration step.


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
