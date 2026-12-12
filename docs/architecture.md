# Architecture

> ExportSarthi, Working-branch baseline `5ce1113`. AI proposes. Evidence verifies. Deterministic computation decides. Unknown = UNVERIFIABLE, never fake READY.


## System
```mermaid
flowchart LR
  U[Exporter / judge] --> FE[React 19 + Vite frontend]
  FE -->|REST /api/v1| BE[FastAPI backend]
  BE --> DOM[Deterministic domain engines]
  BE --> AI[NVIDIA document intelligence - optional]
  BE --> DB[(Supabase Postgres)]
  BE --> ST[(Supabase Storage - private bucket)]
  BE -. DEMO_MODE .-> MEM[(In-memory repository)]
```
## Layers
| Layer | Path | Role |
|---|---|---|
| Frontend | `frontend/src/` | Landing, shipment workspace, six module panels |
| API | `backend/app/main.py` | Shipments, documents, obligations, evaluate, regulatory |
| Operations | `backend/app/modules/operations/` | Feasibility, impact graph, live events, email ingest |
| Vachan/Amendments | `backend/app/modules/vachan_amendments/` | Extraction, evidence, version resolution |
| Regulatory/Finance | `backend/app/modules/regulatory_finance/` | Tithi catalogue, incentives, penalties |
| Persistence | `backend/app/persistence.py`, `repository.py` | Supabase/Postgres or in-memory demo |
## Honest shortcomings
No auth/tenancy yet; DEMO_MODE in-memory default; operations store in-memory despite migrations; no deployment config; monolith files (`main.py`, `App.tsx`); three API clients; no CI.
