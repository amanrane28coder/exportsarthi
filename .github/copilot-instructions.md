# ExportSarthi Copilot instructions

Before changing code, read:
1. /AGENTS.md
2. /TEAM_SYNC.md
3. /HUMAN_ACTIONS.md
4. Your role prompt under /docs/agents/
5. Both coordination status files
6. /docs/contracts/openapi.yaml when available

Active branch: Working-branch. Target stack: React/Vite/TypeScript + Python/FastAPI + Supabase PostgreSQL/Storage. Do not add a Node/Fastify API backend or SQLite production database.

Inspect real files and run baseline checks before changing anything. Respect frontend/backend ownership. Backend owns OpenAPI. Use source evidence and human review; deterministic code decides. Never put secrets in source, browser code or VITE variables. After each tested phase, commit/push and update only your own status log. Fetch/rebase before pushing; never force-push.


Continuous sync: VS Code auto-fetch is configured every 120 seconds, but fetch does not pull. At each task/phase boundary, after peer handoff, before shared-contract edits and before push, explicitly fetch and pull/rebase the latest origin/Working-branch when your tree is clean. Use separate local clones, commit tested slices, respect ownership, and never force-push or hard-reset. Read the peer's status after pulling.


## Auto-pull peer commits into this local machine

The repo includes a safe watcher and VS Code tasks. Run **Terminal → Run Task → ExportSarthi: Auto-sync Working-branch** in your local clone.

It fetches every 30 seconds and fast-forwards the actual local files from origin/Working-branch only if the tree is clean, the current branch is correct, there are no unpushed local commits and the update is a fast-forward. Therefore peer commits appear in your local project, not merely in remote-tracking refs.

If saved local edits or untracked files exist, it fetches but defers pulling. Finish and commit a coherent slice; do not expect the watcher to overwrite your work. Before editing shared files, pause using the Git metadata sentinel documented in docs/coordination/CONTINUOUS_SYNC.md.

When the watcher reports UPDATED LOCAL FILES, inspect the new commit and re-read the peer status before continuing. The watcher updates files on disk but cannot automatically refresh the AI conversation/model context. Keep the handoff re-read protocol.

Use separate local clones. Never run both agents in the same working directory.
