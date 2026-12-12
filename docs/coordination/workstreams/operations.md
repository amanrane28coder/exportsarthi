# Workstream 2 — Operational Intelligence handoff

Branch: `feature/operations-graph` from Working-branch `7f65281`.
Features: Promise-to-Physical Feasibility + Shipment Impact Graph.
Backend: `backend/app/modules/operations/` (models/engine/store/router), generic operational
record covering supplier/material/bom/procurement/production/inspection/certificate/packing/
transport/vessel/port_milestone/cutoff with provenance + source. Named helpers for each
record type; scheduling backward/forward, working-day calendar + holidays, missing-duration
abstention, slack, critical path; graph build/validate/add-dependency/trace/simulate
(reversible)/confirm/cancel/report. CSV import source-labelled.
Persistence: migration `supabase/migrations/004_operations_graph.sql` (operational_records,
operational_dependencies, operational_impact_reports, RLS). Runtime store is JSON-file backed
when `OPERATIONS_STORE_PATH` set (restart-safe demo), in-memory otherwise; Supabase table
adapter is the production follow-up. Audit events recorded via existing repository.
Frontend: `frontend/src/modules/operations/OperationsPanel.tsx` wired into App workspace —
record form (all types), schedule table, critical path, XYFlow graph, simulate/confirm/cancel.
Shared-file changes (minimal): `backend/app/main.py` router import+include (2 lines),
`frontend/src/App.tsx` lazy import + panel mount.
Contract: `docs/contracts/modules/operations.yaml`.
Acceptance: procurement +4d simulation propagates to production/cut-off, classifications,
cancel restores, confirm persists report — covered in backend tests.
No invented lead times/capacities/carrier data; provenance labels preserved.

Live events + CSV preview (Dec 12): operational_events (migration 005) PENDING/CONFIRMED/
REJECTED with old/new values, source, provenance, evidence, timestamps. Pending never changes
records; confirm applies shift/new_values, runs impact simulation when planning/deadline
supplied, persists report + audit; reject is no-change. CSV preview endpoint parses/validates/
diffs (create/duplicate) with no write; confirm import is atomic (duplicates/errors rejected).
Frontend: pending inbox with evidence before/after + confirm/reject, report-live-update form,
CSV file/paste preview table + confirm import, provenance/source/as-of badges, refresh after
confirm. Webhook not added (event create endpoint is the ingestion point; signed partner
webhook is follow-up). Tests: backend 68/68, frontend 14/14, build+lint clean.
