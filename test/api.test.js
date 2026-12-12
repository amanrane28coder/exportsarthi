import test from "node:test";
import assert from "node:assert/strict";
import { createServer } from "../src/server.js";
import { openDatabase } from "../src/db.js";

test("health and shipment lifecycle", async (t) => {
  const db = openDatabase(":memory:");
  const app = createServer({ db, logger: false, uploadsDir: "./test-uploads" });
  t.after(() => app.close());

  const health = await app.inject({ method: "GET", url: "/api/v1/health" });
  assert.equal(health.statusCode, 200);
  assert.deepEqual(health.json(), { status: "ok", contract_version: "1.0.0" });

  const created = await app.inject({
    method: "POST",
    url: "/api/v1/shipments",
    payload: {
      shipment_reference: "ES-TEST-001",
      product: "garments",
      destination: "UAE",
      quantity: 5200,
      unit: "pieces",
      iec: true,
      ad_code_registered: false,
      gst_lut: false,
      igst_paid: true,
      rcmc: true
    }
  });
  assert.equal(created.statusCode, 201);
  const shipment = created.json();

  const evaluation = await app.inject({
    method: "POST",
    url: `/api/v1/shipments/${shipment.id}/evaluate`
  });
  assert.equal(evaluation.statusCode, 200);
  assert.equal(evaluation.json().final_verdict, "BLOCKED");

  const workspace = await app.inject({
    method: "GET",
    url: `/api/v1/shipments/${shipment.id}/workspace`
  });
  assert.equal(workspace.statusCode, 200);
  assert.equal(workspace.json().shipment.shipment_reference, "ES-TEST-001");
});

test("shipment validation and missing resource", async (t) => {
  const db = openDatabase(":memory:");
  const app = createServer({ db, logger: false, uploadsDir: "./test-uploads" });
  t.after(() => app.close());

  const invalid = await app.inject({ method: "POST", url: "/api/v1/shipments", payload: {} });
  assert.equal(invalid.statusCode, 400);
  assert.equal(invalid.json().error.code, "VALIDATION_ERROR");

  const missing = await app.inject({ method: "GET", url: "/api/v1/shipments/not-found" });
  assert.equal(missing.statusCode, 404);
});
