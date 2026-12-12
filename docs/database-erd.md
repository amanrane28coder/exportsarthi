# Database ERD

> ExportSarthi, Working-branch baseline `5ce1113`. AI proposes. Evidence verifies. Deterministic computation decides. Unknown = UNVERIFIABLE, never fake READY.


Migrations `supabase/migrations/001`-`006`, RLS enabled (policies incomplete - known gap).
```mermaid
erDiagram
  SHIPMENTS ||--o{ DOCUMENTS : has
  SHIPMENTS ||--o{ OBLIGATIONS : has
  DOCUMENTS ||--o{ EXTRACTED_FACTS : yields
  DOCUMENTS ||--o{ SOURCE_REFERENCES : cites
  SHIPMENTS ||--o{ AMENDMENTS : has
  SHIPMENTS ||--o{ OPERATIONAL_RECORDS : has
  OPERATIONAL_RECORDS ||--o{ OPERATIONAL_DEPENDENCIES : depends
  SHIPMENTS ||--o{ OPERATIONAL_EVENTS : receives
  OPERATIONAL_EVENTS ||--o| IMPACT_REPORTS : produces
  SHIPMENTS ||--o{ FINANCIAL_EXPOSURES : has
  SHIPMENTS ||--o{ FEASIBILITY_PLANS : has
  STATUTORY_RULES ||--o{ EVALUATIONS : evaluated
  SHIPMENTS ||--o{ AUDIT_EVENTS : audited
```
Tables include shipments, documents, source_references, extracted_facts, obligations, statutory_rules, financial_exposures, amendments, feasibility_plans, evaluations, audit_events, vachan document versions, operational records/dependencies/reports/events, regulatory sources/rules/incentive schedules. Note: operations runtime store is currently in-memory; migration exists, wiring is pending.
