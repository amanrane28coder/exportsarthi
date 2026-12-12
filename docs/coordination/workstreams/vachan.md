# Workstream 1: Vachan and Amendment Intelligence

## Status

Implementation is isolated under `backend/app/modules/vachan_amendments/` and
`frontend/src/modules/vachan/`. It does not register routes in the central
FastAPI app or modify shared models, repositories, OpenAPI, API client, or
`App.tsx`. The integration owner must mount the router and panel as described
below.

The module contract is additive to central OpenAPI 0.1.9:
[`docs/contracts/modules/vachan-amendments.yaml`](../../contracts/modules/vachan-amendments.yaml).
It describes module routes without changing the backend-owned central contract.

## Capabilities

- Validates extension, MIME, file signature, archive entries, size, and text
  encoding before storing original bytes.
- Parses digital and scanned PDF, DOCX paragraphs/tables, XLSX worksheets,
  CSV, TXT, and EML. Scanned pages are rendered and sent to NVIDIA Nemotron
  Parse when the NVIDIA provider is configured. Docling is an optional,
  pinned layout/table-processing extra.
- Produces typed extraction proposals for buyer, seller, product, quantity,
  contract value, currency, destination, Incoterm, dates, terms, and obligation
  clauses. AI proposals are validated against extracted source text; a quote
  must resolve to one unique source location. No proposal is auto-confirmed.
- Tracks document predecessor and email-attachment relationships, sender,
  received time, email attachment names, field changes, candidate supersession,
  and append-only human decisions. Timestamp order alone never confirms
  supersession.
- Stores processing metadata, text segments, extraction results, version
  relationships, and review decisions through in-memory demo and SQLAlchemy
  adapters. Original bytes continue to use the existing private Storage adapter.
- Successful extraction is idempotent. Failed processing retains a retryable
  failure state; a failed original-file upload does not create document
  metadata.

## API examples

The following paths are relative to `/api/v1`. Authentication must be applied
by the host application's existing authorization layer before production use.

Upload:

```http
POST /shipments/{shipment_id}/vachan/documents
Content-Type: multipart/form-data

file=@purchase-order.pdf
document_type=purchase_order
predecessor_document_id={optional-document-uuid}
```

Illustrative response:

```json
{
  "document": {
    "id": "8cefa650-33b9-4c93-b9d1-466715b1ce88",
    "document_type": "purchase_order",
    "filename": "purchase-order.pdf",
    "mime_type": "application/pdf",
    "processing_status": "uploaded",
    "uploaded_at": "2026-06-10T10:00:00Z"
  },
  "sha256": "<64-character-content-digest>",
  "duplicate": false,
  "predecessor_document_id": null,
  "relationship_status": "unlinked"
}
```

Extract:

```http
POST /shipments/{shipment_id}/vachan/documents/{document_id}/extract
```

The response contains typed `facts`, `candidate_obligations`, warnings, and
`evidence_locations`. `facts` and obligations remain proposals. A human must
call `PATCH /shipments/{shipment_id}/vachan/obligations/{obligation_id}/decision`
with `{"decision":"confirm"}` or `{"decision":"reject"}`.

Amendments:

- `GET /shipments/{shipment_id}/vachan/amendments/history` returns the complete
  version chain, amendment candidates, and append-only decisions.
- `POST /shipments/{shipment_id}/vachan/amendments/{amendment_id}/resolve`
  accepts `confirm_supersession`, `reject_supersession`, or `needs_review` and
  an optional reviewer note. A confirmed supersession requests downstream
  re-evaluation; it does not infer a decision from document timestamps.

See the module YAML for full request/response and error schemas.

## Host integration

The module router is a factory and is deliberately not included in the central
application by this workstream. The integration owner should build it with the
same canonical repository instance used by the existing application:

```python
from app.modules.vachan_amendments.dependencies import build_vachan_service
from app.modules.vachan_amendments.router import create_vachan_router

vachan_service = build_vachan_service(repository)
app.include_router(
    create_vachan_router(lambda: vachan_service),
    prefix="/api/v1",
)
```

Before exposing these routes, bind them to the host's verified shipment-level
authorization dependency. The module does not claim user authentication or
production authorization.

The frontend integration is likewise isolated from `App.tsx` and the shared
client. The module panel renders document version links, sender/date metadata,
email attachment names, old/new amendment fields, and reviewer actions:

```tsx
import { createVachanModuleApi } from './modules/vachan/api'
import { VachanAmendmentsPanel } from './modules/vachan/VachanAmendmentsPanel'

const vachanApi = createVachanModuleApi()

<VachanAmendmentsPanel
  shipmentId={shipment.id}
  initialDocuments={shipment.documents}
  api={vachanApi}
  onWorkspaceRefresh={refreshShipment}
/>
```

The adapter only calls the FastAPI module routes. It does not access Supabase
directly or contain credentials. `VITE_API_BASE_URL` may configure the API
origin; it must never contain a secret.

## Persistence and migration

Apply migrations 001 and 002 before `supabase/migrations/003_vachan_amendments.sql`.
The shared `HUMAN_ACTIONS.md` migration checklist currently names only 001 and
002; the team lead must add 003 to that checklist before live setup. Migration
003 adds:

- `vachan_processing_records`, keyed by document, with a unique
  `(shipment_id, content_sha256)` idempotency key.
- `vachan_document_versions`, preserving predecessor/attachment links, sender,
  received date, parsed email attachment names, and relationship provenance.
- `vachan_amendment_decisions`, with a database trigger rejecting update and
  delete operations.
- Shipment/time indexes and RLS enabled on all three new tables.

The migration has not been applied to a live Supabase project in this
workstream. The tables have RLS enabled without browser policies; database
access must remain on the authorized server path. Configure the existing
private document bucket and backend Supabase credentials using the steps in
`HUMAN_ACTIONS.md`.

## Dependencies and configuration

Pinned backend processing dependencies in `backend/pyproject.toml`:

- `httpx==0.28.1` (aligned with the existing HTTP stack)
- `pypdf==5.4.0`, `pypdfium2==4.30.1`, `Pillow==11.2.1`
- `python-docx==1.1.2`, `openpyxl==3.1.5`
- Optional `docling==2.151.1` in the `document-layout` extra

NVIDIA is disabled by default (`AI_PROVIDER=none`). Configure its key only in
the ignored backend environment file. Do not copy it to a frontend variable,
source file, or GitHub/chat. The deterministic parser path requires no AI key.
Live NVIDIA, private Storage, and Supabase PostgreSQL requests were not run.

## Tests and handoff

Implementation commit SHA: `41fab4d8bc88b7bb8bd268d023376a900e15d9c4`.
Branch: `feature/vachan-amendments` (isolated from the newer
`origin/Working-branch` integration commits).

- Full backend regression: **69 passed**, including **24 Vachan module tests**.
- Frontend tests: **13 passed**; TypeScript/Vite production build passed;
  Oxlint passed without findings.
- Module OpenAPI fragment parsed as OpenAPI 3.1 YAML with 8 paths and 14
  schemas.
- One existing Starlette/AnyIO deprecation warning remains in backend tests.
  Vite emitted a non-failing dependency directive warning for
  `react-compiler-runtime`.
- Remote database migration, NVIDIA, and Supabase Storage smoke tests: pending
  live project connection and human approval.

### Handoff

- The integration owner can mount the isolated router and use the panel adapter
  using the snippets above; central integration files were intentionally left
  unchanged.
- Team lead: add migration 003 to `HUMAN_ACTIONS.md` (the current checklist
  lists only migrations 001 and 002), and retain the requirement for
  shipment-level authorization before exposing these routes.
- Human: apply migrations 001, 002, then 003 to the selected Supabase project;
  verify the private `shipment-documents` bucket and server-only credentials;
  then run live database/Storage smoke tests. No production success is claimed.
- Before merging to `Working-branch`, compare this isolated implementation
  with the later Phase 1 work already on `origin/Working-branch`. The fetched
  Working-branch head is `7f65281`; its central OpenAPI contract is 0.1.11 and
  its backend status reports a separate NVIDIA/multi-format ingestion path.
  The existing central routes include `/shipments/{shipment_id}/documents`
  and `/amendments`; this module exposes isolated `/vachan/...` routes.
  Integration must choose one route/service path rather than register duplicate
  extraction and amendment workflows. This branch was kept on its requested
  `1e8b6bd` / 0.1.9 baseline and does not include unrelated integration commits.
