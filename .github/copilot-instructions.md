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
