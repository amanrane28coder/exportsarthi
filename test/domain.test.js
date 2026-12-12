import test from "node:test";
import assert from "node:assert/strict";
import { evaluateShipment, calculatePenaltyExposure } from "../src/domain/evaluate.js";

test("unknown evidence prevents READY verdict", () => {
  const evaluation = evaluateShipment({
    id: "shipment-1",
    shipment_reference: "ES-1",
    product: "electronics",
    destination: "Singapore",
    quantity: null,
    unit: null,
    iec: true,
    ad_code_registered: true,
    gst_lut: true,
    rcmc: true
  });
  assert.equal(evaluation.final_verdict, "UNVERIFIABLE");
  assert.equal(evaluation.unverifiable_items.length, 1);
});

test("clear clean shipment is ready", () => {
  const evaluation = evaluateShipment({
    id: "shipment-2",
    shipment_reference: "ES-2",
    product: "engineering",
    destination: "Singapore",
    quantity: 10,
    unit: "units",
    iec: true,
    ad_code_registered: true,
    gst_lut: true,
    rcmc: true
  });
  assert.equal(evaluation.final_verdict, "READY_TO_FILE");
});

test("penalty uses decimal-safe cents arithmetic", () => {
  const exposure = calculatePenaltyExposure({
    currency: "USD",
    contractValue: 21000,
    penaltyPercent: 1,
    delayDays: 2
  });
  assert.equal(exposure.amount, "420.00");
  assert.equal(exposure.exposure_type, "CONFIRMED_EXPOSURE");
});
