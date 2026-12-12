import Fastify from "fastify";
import multipart from "@fastify/multipart";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { openDatabase } from "./db.js";
import { evaluateShipment, calculatePenaltyExposure } from "./domain/evaluate.js";
import { buildImpactGraph } from "./domain/graph.js";

export function createServer(options = {}) {
  const app = Fastify({ logger: options.logger ?? false });
  app.register(multipart, { limits: { fileSize: 10 * 1024 * 1024 } });

  const db = options.db ?? openDatabase(options.databasePath ?? path.join(process.cwd(), "data", "exportsarthi.db"));
  const uploadsDir = options.uploadsDir ?? path.join(process.cwd(), "uploads");
  fs.mkdirSync(uploadsDir, { recursive: true });

  function error(reply, statusCode, code, message, details) {
    return reply.code(statusCode).send({ error: { code, message, ...(details ? { details } : {}) } });
  }

  function audit(shipmentId, eventType, previousValue, newValue, evidenceReference = null) {
    db.prepare(`
      INSERT INTO audit_events (id, shipment_id, event_type, previous_value, new_value, actor, timestamp, evidence_reference)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    `).run(
      crypto.randomUUID(),
      shipmentId,
      eventType,
      previousValue ? JSON.stringify(previousValue) : null,
      newValue ? JSON.stringify(newValue) : null,
      "system",
      new Date().toISOString(),
      evidenceReference ? JSON.stringify(evidenceReference) : null
    );
  }

  function getShipmentRow(id) {
    return db.prepare("SELECT * FROM shipments WHERE id = ?").get(id);
  }

  function shipmentFromRow(row) {
    return row ? { id: row.id, ...JSON.parse(row.canonical_json) } : null;
  }

  function allDocuments(shipmentId) {
    return db.prepare("SELECT * FROM documents WHERE shipment_id = ? ORDER BY uploaded_at").all(shipmentId).map((row) => ({
      id: row.id,
      shipment_id: row.shipment_id,
      document_type: row.document_type,
      filename: row.filename,
      mime_type: row.mime_type,
      storage_reference: row.storage_reference,
      original_text: row.original_text,
      processing_status: row.processing_status,
      uploaded_at: row.uploaded_at
    }));
  }

  app.get("/api/v1/health", async () => ({ status: "ok", contract_version: "1.0.0" }));

  app.post("/api/v1/shipments", async (request, reply) => {
    const body = request.body || {};
    if (!body.shipment_reference || !body.product || !body.destination) {
      return error(reply, 400, "VALIDATION_ERROR", "shipment_reference, product and destination are required", [
        { field: "shipment_reference" }, { field: "product" }, { field: "destination" }
      ]);
    }
    if (body.shipment_reference && db.prepare("SELECT id FROM shipments WHERE shipment_reference = ?").get(body.shipment_reference)) {
      return error(reply, 409, "DUPLICATE_SHIPMENT", "A shipment with this reference already exists");
    }

    const id = crypto.randomUUID();
    const now = new Date().toISOString();
    db.prepare("INSERT INTO shipments (id, shipment_reference, canonical_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)").run(
      id,
      body.shipment_reference,
      JSON.stringify(body),
      now,
      now
    );
    audit(id, "shipment.created", null, body);
    const shipment = shipmentFromRow(getShipmentRow(id));
    return reply.code(201).send(shipment);
  });

  app.get("/api/v1/shipments/:id", async (request, reply) => {
    const row = getShipmentRow(request.params.id);
    if (!row) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    return shipmentFromRow(row);
  });

  app.post("/api/v1/shipments/:id/documents", async (request, reply) => {
    const shipment = shipmentFromRow(getShipmentRow(request.params.id));
    if (!shipment) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    if (!request.isMultipart()) return error(reply, 400, "VALIDATION_ERROR", "A multipart file upload is required");

    const parts = await request.parts();
    let documentType = "other";
    let filePart = null;
    for await (const part of parts) {
      if (part.type === "file") filePart = part;
      else if (part.fieldname === "document_type") documentType = part.value;
    }
    if (!filePart) return error(reply, 400, "VALIDATION_ERROR", "file is required");

    const extension = path.extname(filePart.filename).toLowerCase();
    const allowedExtensions = new Set([".txt", ".csv", ".eml"]);
    if (!allowedExtensions.has(extension)) {
      return error(reply, 415, "UNSUPPORTED_DOCUMENT", "Only TXT, CSV and EML documents are supported by the local adapter");
    }

    const id = crypto.randomUUID();
    const safeName = `${id}${extension}`;
    const storageReference = path.join(uploadsDir, safeName);
    const chunks = [];
    for await (const chunk of filePart.file) chunks.push(chunk);
    fs.writeFileSync(storageReference, Buffer.concat(chunks));
    const originalText = fs.readFileSync(storageReference, "utf8");
    const now = new Date().toISOString();

    db.prepare(`
      INSERT INTO documents (id, shipment_id, document_type, filename, mime_type, storage_reference, original_text, processing_status, uploaded_at)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
    `).run(id, shipment.id, documentType, filePart.filename, filePart.mimetype, safeName, originalText, "completed", now);
    audit(shipment.id, "document.uploaded", null, { id, document_type: documentType, filename: filePart.filename });
    const document = allDocuments(shipment.id).find((item) => item.id === id);
    return reply.code(202).send(document);
  });

  app.post("/api/v1/shipments/:id/analyze", async (request, reply) => {
    const shipment = shipmentFromRow(getShipmentRow(request.params.id));
    if (!shipment) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    const documents = allDocuments(shipment.id);
    if (!documents.length) return error(reply, 422, "EXTRACTION_FAILED", "No uploaded documents are available for analysis");

    const facts = [];
    const obligations = [];
    for (const document of documents) {
      const text = document.original_text || "";
      const quantityMatch = text.match(/quantity\s*[:=-]?\s*(\d+(?:,\d+)*)/i);
      if (quantityMatch) {
        const fact = {
          id: crypto.randomUUID(),
          shipment_id: shipment.id,
          document_id: document.id,
          field_name: "quantity",
          extracted_value: quantityMatch[1],
          normalized_value: Number(quantityMatch[1].replace(/,/g, "")),
          confidence: 0.9,
          verification_status: "unverified",
          source_reference: { document_id: document.id, quoted_text: quantityMatch[0] }
        };
        facts.push(fact);
        db.prepare("INSERT INTO extracted_facts (id, shipment_id, document_id, fact_json) VALUES (?, ?, ?, ?)").run(fact.id, shipment.id, document.id, JSON.stringify(fact));
      }

      const quotation = text.match(/([^.]*partial shipment[^.]*\.)/i)?.[1] || text.match(/([^.]*one lot[^.]*\.)/i)?.[1];
      if (quotation) {
        const obligation = {
          id: crypto.randomUUID(),
          shipment_id: shipment.id,
          source_document_id: document.id,
          obligation_type: "logistics",
          requirement: quotation.trim(),
          applies_if: { context: "confirmed_buyer_requirement" },
          satisfied_if: { evidence: "shipping_and_packing_evidence" },
          severity: "blocking",
          evidence_required: ["invoice", "packing_list", "shipment_evidence"],
          source_reference: { document_id: document.id, quoted_text: quotation.trim() },
          confirmation_status: "candidate",
          fulfilment_status: "unverifiable"
        };
        obligations.push(obligation);
        db.prepare("INSERT INTO obligations (id, shipment_id, obligation_json) VALUES (?, ?, ?)").run(obligation.id, shipment.id, JSON.stringify(obligation));
      }
    }
    audit(shipment.id, "document.analyzed", null, { facts: facts.length, obligations: obligations.length });
    return { document: documents[0], extracted_facts: facts, obligations };
  });

  app.get("/api/v1/shipments/:id/workspace", async (request, reply) => {
    const row = getShipmentRow(request.params.id);
    if (!row) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    const shipment = shipmentFromRow(row);
    const evaluation = evaluateShipment(shipment);
    db.prepare("INSERT INTO evaluations (id, shipment_id, evaluated_at, evaluation_json) VALUES (?, ?, ?, ?)").run(evaluation.id, shipment.id, evaluation.evaluated_at, JSON.stringify(evaluation));
    return reply.send(await workspace(shipment));
  });

  app.get("/api/v1/shipments/:id/obligations", async (request, reply) => {
    const row = getShipmentRow(request.params.id);
    if (!row) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    const data = db.prepare("SELECT obligation_json FROM obligations WHERE shipment_id = ?").all(request.params.id).map((item) => JSON.parse(item.obligation_json));
    return { data };
  });

  app.patch("/api/v1/obligations/:id", async (request, reply) => {
    const row = db.prepare("SELECT * FROM obligations WHERE id = ?").get(request.params.id);
    if (!row) return error(reply, 404, "OBLIGATION_NOT_FOUND", "Obligation was not found");
    const obligation = JSON.parse(row.obligation_json);
    const next = { ...obligation, ...request.body };
    if (next.confirmation_status && !["candidate", "confirmed", "rejected", "superseded"].includes(next.confirmation_status)) {
      return error(reply, 400, "VALIDATION_ERROR", "Invalid confirmation_status");
    }
    if (next.fulfilment_status && !["satisfied", "unmet", "unverifiable", "not_applicable"].includes(next.fulfilment_status)) {
      return error(reply, 400, "VALIDATION_ERROR", "Invalid fulfilment_status");
    }
    db.prepare("UPDATE obligations SET obligation_json = ? WHERE id = ?").run(JSON.stringify(next), request.params.id);
    audit(next.shipment_id, "obligation.updated", obligation, next);
    return next;
  });

  app.post("/api/v1/shipments/:id/evaluate", async (request, reply) => {
    const row = getShipmentRow(request.params.id);
    if (!row) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    const shipment = shipmentFromRow(row);
    const evaluation = evaluateShipment(shipment);
    db.prepare("INSERT INTO evaluations (id, shipment_id, evaluated_at, evaluation_json) VALUES (?, ?, ?, ?)").run(evaluation.id, shipment.id, evaluation.evaluated_at, JSON.stringify(evaluation));
    audit(shipment.id, "shipment.evaluated", null, evaluation);
    return evaluation;
  });

  app.post("/api/v1/shipments/:id/replay", async (request, reply) => {
    const row = getShipmentRow(request.params.id);
    if (!row) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    const { before_date, after_date } = request.body || {};
    if (!before_date || !after_date) return error(reply, 400, "VALIDATION_ERROR", "before_date and after_date are required");
    const shipment = shipmentFromRow(row);
    const before = evaluateShipment({ ...shipment, rules_event_date: before_date });
    const after = evaluateShipment({ ...shipment, rules_event_date: after_date });
    return { before, after, newly_applicable: [], expired: [], changed_verdict: before.final_verdict !== after.final_verdict };
  });

  app.get("/api/v1/shipments/:id/impact-graph", async (request, reply) => {
    const row = getShipmentRow(request.params.id);
    if (!row) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    const shipment = shipmentFromRow(row);
    const graph = await workspaceGraph(shipment);
    return graph;
  });

  app.get("/api/v1/shipments/:id/audit", async (request, reply) => {
    const row = getShipmentRow(request.params.id);
    if (!row) return error(reply, 404, "SHIPMENT_NOT_FOUND", "Shipment was not found");
    const data = db.prepare("SELECT * FROM audit_events WHERE shipment_id = ? ORDER BY timestamp").all(request.params.id).map((item) => ({
      id: item.id,
      shipment_id: item.shipment_id,
      event_type: item.event_type,
      previous_value: item.previous_value ? JSON.parse(item.previous_value) : null,
      new_value: item.new_value ? JSON.parse(item.new_value) : null,
      actor: item.actor,
      timestamp: item.timestamp,
      evidence_reference: item.evidence_reference ? JSON.parse(item.evidence_reference) : null
    }));
    return { data };
  });

  function loadJsonRows(table, shipmentId, jsonColumn) {
    return db.prepare(`SELECT ${jsonColumn} FROM ${table} WHERE shipment_id = ?`).all(shipmentId).map((item) => JSON.parse(item[jsonColumn]));
  }

  async function workspaceGraph(shipment) {
    const documents = allDocuments(shipment.id);
    const obligations = loadJsonRows("obligations", shipment.id, "obligation_json");
    const dependencies = loadJsonRows("dependencies", shipment.id, "dependency_json");
    const exposures = loadJsonRows("financial_exposures", shipment.id, "exposure_json");
    const evaluation = evaluateShipment(shipment);
    return buildImpactGraph(shipment, documents, obligations, dependencies, exposures, evaluation);
  }

  async function workspace(shipment) {
    const documents = allDocuments(shipment.id);
    const facts = db.prepare("SELECT fact_json FROM extracted_facts WHERE shipment_id = ?").all(shipment.id).map((item) => JSON.parse(item.fact_json));
    const obligations = loadJsonRows("obligations", shipment.id, "obligation_json");
    const amendments = loadJsonRows("amendments", shipment.id, "amendment_json");
    const rules = db.prepare("SELECT rule_json FROM statutory_rules").all().map((item) => JSON.parse(item.rule_json));
    const dependencies = loadJsonRows("dependencies", shipment.id, "dependency_json");
    const exposures = loadJsonRows("financial_exposures", shipment.id, "exposure_json");
    const evaluation = evaluateShipment(shipment);
    const graph = buildImpactGraph(shipment, documents, obligations, dependencies, exposures, evaluation);
    const auditData = db.prepare("SELECT * FROM audit_events WHERE shipment_id = ? ORDER BY timestamp").all(shipment.id).map((item) => ({
      id: item.id,
      shipment_id: item.shipment_id,
      event_type: item.event_type,
      previous_value: item.previous_value ? JSON.parse(item.previous_value) : null,
      new_value: item.new_value ? JSON.parse(item.new_value) : null,
      actor: item.actor,
      timestamp: item.timestamp,
      evidence_reference: item.evidence_reference ? JSON.parse(item.evidence_reference) : null
    }));
    return { shipment, documents, facts, obligations, amendments, rules, dependencies, exposures, evaluation, graph, audit: auditData };
  }

  app.decorate("db", db);
  app.addHook("onClose", async () => db.close());
  return app;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const app = createServer();
  app.listen({ host: "127.0.0.1", port: Number(process.env.PORT || 3000) }).catch((error) => {
    console.error(error);
    process.exit(1);
  });
}
