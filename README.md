# ExportSarthi — Export Compliance & Incentive Assistant

**LogiTHON 2026 · Challenge 02: AI-Powered Export Documentation & Intelligence**
Team Void — Aman Rane (lead) · Harsh Gosavi · Omkar Musale.

A deterministic rule gate for Indian exporters. Tell it the product, the destination,
what you already hold (IEC, AD Code, GST LUT, RCMC) and how you ship — it returns:

- a **gate verdict** (BLOCKED / CAN SHIP WITH WARNINGS / READY TO FILE) with a readiness score,
- the **exact document checklist** for that shipment,
- the **compliance duties** that apply (US FDA, EU CE/REACH, SCOMET, destination rules), and
- an **incentive map** — RoDTEP, duty drawback, Advance Authorisation, EPCG, interest
  equalisation, FTA preference margins — surfaced at filing time.

Every item carries its **basis** (FTP 2023, DGFT, Customs Act, RBI/FEMA, UAE CEPA,
Australia ECTA). The rules decide; nothing is an uncited claim.

## Run it

Open `index.html` in any browser — single file, zero dependencies, works offline.
Two demo scenarios are built in (garments → UAE; pharma → USA).

*Prototype for LogiTHON Round 1. Knowledge base curated from published sources;
incentive rates are notified per HS code and change by notification, so the
assistant always points to the live source instead of quoting a stale number.
Decision support, not legal advice.*

## Backend API

The first Node.js API slice persists canonical shipments and documents in SQLite.
It exposes the health, shipment, analysis, workspace, obligation, evaluation,
replay, impact graph and audit endpoints defined in
[`docs/contracts/openapi.yaml`](docs/contracts/openapi.yaml).

```powershell
npm install
npm start
```

The API listens on `http://127.0.0.1:3000/api/v1`. Run tests with `npm test`.
Uploads are stored outside the public frontend directory in `uploads/`; SQLite
data is stored in `data/exportsarthi.db`. Both locations are excluded from Git.
