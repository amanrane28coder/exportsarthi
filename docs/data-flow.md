# Data Flow

> ExportSarthi, Working-branch baseline `5ce1113`. AI proposes. Evidence verifies. Deterministic computation decides. Unknown = UNVERIFIABLE, never fake READY.


```mermaid
sequenceDiagram
  participant U as User
  participant FE as Frontend
  participant BE as FastAPI
  participant AI as NVIDIA (optional)
  participant DB as Supabase / memory
  U->>FE: Upload document or email
  FE->>BE: POST documents / events/ingest-email
  BE->>AI: Structured extraction proposal
  AI-->>BE: Fields + evidence quote
  BE->>BE: Deterministic quote verification
  BE->>DB: PENDING obligation / event + audit
  U->>FE: Confirm or reject
  FE->>BE: decision / confirm
  BE->>BE: Recalculate feasibility, graph, money, verdict
  BE-->>FE: Updated workspace
```
Provenance on every record: VERIFIED / USER_INPUT / TYPICAL / UNVERIFIABLE, source, timestamps. Simulated data labelled. No invented rates, lead times, or carrier confirmations.
