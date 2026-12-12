# ExportSarthi — Export Fulfilment Intelligence

**Team Void · XportPRO-sponsored Problem Statement 2**

ExportSarthi helps Indian MSME exporters answer one question:

> **Is this shipment ready to file, and if not, what is missing?**

It evaluates buyer obligations, document evidence, amendments, supplier/production feasibility, effective-dated statutory rules and supported financial exposure through one deterministic shipment evaluation.

## Six modules

1. **Vachan** — Buyer Obligation Compiler.
2. **Amendment Intelligence** — PO/email revision and supersession review.
3. **Promise-to-Physical Feasibility** — supplier, production, certificate, packing and logistics dependencies.
4. **Tithi** — effective-dated statutory rules and historical replay.
5. **Money-at-Risk Ledger** — source-backed contractual exposure and verified incentive information.
6. **Shipment Impact Graph** — connected dependencies and impact propagation.

## Target architecture

- Frontend: React + Vite + TypeScript.
- Backend: Python + FastAPI + Pydantic.
- Database: Supabase PostgreSQL.
- Original documents: private Supabase Storage.
- AI: optional provider adapter for extraction proposals only.
- Final decisions: deterministic backend domain engine.

The original Round 1 index.html remains as a legacy reference until its business rules are characterized and ported with regression tests.

## Development coordination

- Active branch: Working-branch.
- Read AGENTS.md and TEAM_SYNC.md before editing.
- Check HUMAN_ACTIONS.md for credentials, Supabase setup and deployments requiring the project owner.
- Frontend prompt: docs/agents/frontend-agent-prompt.md.
- Backend prompt: docs/agents/backend-agent-prompt.md.
- Shared API contract: docs/contracts/openapi.yaml.
- Each agent updates only its own coordination status file.

## Current status

The original static prototype is the current verified baseline. React/Vite, FastAPI and Supabase are the target architecture and must not be described as deployed until implementation and live configuration have been tested.

## Trust principles

AI proposes structured information; source evidence verifies it; deterministic computation decides; humans resolve ambiguity. Missing evidence stays unverifiable. Original documents are preserved. No invented statutory rates, buyer penalties, carrier data or customer savings.

Decision support only; not a guarantee of customs clearance, buyer acceptance or legal compliance.
