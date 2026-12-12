# Deployment

> ExportSarthi, Working-branch baseline `5ce1113`. AI proposes. Evidence verifies. Deterministic computation decides. Unknown = UNVERIFIABLE, never fake READY.


## Current (finale)
```mermaid
flowchart LR
  Safari -->|127.0.0.1:5173| Vite
  Vite -->|127.0.0.1:8000/api/v1| FastAPI
  FastAPI --> Supabase[(Supabase DB + Storage)]
  FastAPI -. fallback .-> Demo[DEMO_MODE in-memory]
```
Run backend `uvicorn app.main:app --port 8000`, frontend `npm run dev -- --port 5173`. CORS must allow both `127.0.0.1:5173` and `localhost:5173`. Seed scripts in `scripts/` recreate demo shipments; in-memory seeds wipe on backend restart.
## Target
Frontend Vercel/Netlify, backend Python host, Supabase Postgres/Storage, HTTPS, CORS allowlist, secrets server-only, health checks, backups, smoke test. No deployment config in repo yet - honest gap. Final PR Working-branch to main only on owner approval.
