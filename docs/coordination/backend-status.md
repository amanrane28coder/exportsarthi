# Backend Status

## Baseline audit

- Branch: `main`
- Remote: `origin/main`
- Runtime: Node.js 24.21.0
- Package manager: npm 11.19.0
- Existing implementation: single-file static `index.html` prototype
- Existing README: run by opening `index.html`; no dependencies
- Existing tests: none found
- Existing backend: none found
- Existing coordination files: none found
- Latest audited commit: `e7694dc`

## Contract freeze

- Contract version: `1.0.0`
- Contract location: `docs/contracts/openapi.yaml`
- Contract commit SHA: `b1cb7a3`
- Contract status: frozen and pushed
- Backend implementation commit SHA: `0877100`

## Endpoint families

- Health
- Shipments
- Shipment documents
- Document analysis
- Shipment workspace
- Obligations
- Shipment evaluation
- Historical replay
- Impact graph
- Audit

## Known limitations

- Existing frontend is a deterministic demo and is not yet integrated with a persistence API.
- No real statutory rule dataset is present; default rules must remain explicitly labelled and cite official sources.
- Document ingestion may use local deterministic adapters in this phase.
- External AI extraction is not enabled and will require explicit configuration.

## Next integration requirement

The first Node API slice is implemented and tested. Frontend integration can now
use `GET /api/v1/health`, shipment creation, document upload, evaluation,
workspace, obligations, replay, impact graph and audit endpoints. External AI
extraction and the full verified statutory rulepack remain outstanding.
