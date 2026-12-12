# API Flow

> ExportSarthi, Working-branch baseline `5ce1113`. AI proposes. Evidence verifies. Deterministic computation decides. Unknown = UNVERIFIABLE, never fake READY.


Base: `/api/v1`, OpenAPI contract in `docs/contracts/openapi.yaml`.
```mermaid
flowchart LR
  H[GET health] --> S[POST/GET shipments]
  S --> W[GET workspace]
  S --> D[POST documents, extract]
  D --> O[GET obligations, PATCH decision]
  S --> AM[GET amendments, POST resolve]
  S --> OP[operations records/events/graph/simulate]
  S --> RG[regulatory sources/rules, tithi replay]
  S --> EX[exposures]
  S --> EV[POST evaluate]
```
Key groups: shipments CRUD/workspace/evaluate; documents+extract; obligations decision/fulfilment; amendments resolve; operations records, CSV preview/import, events ingest-email/confirm/reject, feasibility calculate, graph, simulate confirm/cancel, reports; regulatory sources/rules/review, incentive schedules, tithi replay; exposures; audit-events. Health reports database/storage connected or degraded.
