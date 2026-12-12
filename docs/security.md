# Security

> ExportSarthi, Working-branch baseline `5ce1113`. AI proposes. Evidence verifies. Deterministic computation decides. Unknown = UNVERIFIABLE, never fake READY.


- Secrets server-only in `backend/.env`, gitignored; publishable key frontend-only; never commit keys.
- Private storage bucket `shipment-documents`; upload MIME allowlist + size cap.
- Human confirmation gate: AI extraction and live events never silently overwrite records; audit events persisted.
- Provenance + abstention: unverifiable stays unverifiable.
## Known gaps (honest)
No auth/tenant isolation yet - demo only, do not expose publicly with real data. RLS enabled without complete policies; backend elevated key bypasses RLS. Exposed Supabase secret/DB password from Dec 12 chat must be rotated. NVIDIA trial endpoints may record inputs - no confidential buyer documents until terms reviewed. No virus scanning, observability, or CI yet.
