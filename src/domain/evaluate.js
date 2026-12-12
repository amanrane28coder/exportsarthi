import crypto from "node:crypto";

export const RULESET_VERSION = "1.0.0";

function finding(code, message, severity, evidence = []) {
  return { code, message, severity, evidence };
}

export function evaluateShipment(shipment) {
  const blockers = [];
  const warnings = [];
  const unverifiable = [];

  if (!shipment.iec) {
    blockers.push(finding("IEC_MISSING", "Importer Exporter Code is missing.", "block"));
  }
  if (!shipment.ad_code_registered) {
    blockers.push(finding("AD_CODE_MISSING", "AD Code is not confirmed for the port of export.", "block"));
  }
  if (!shipment.gst_lut && !shipment.igst_paid) {
    warnings.push(finding("GST_EXPORT_MODE_UNCONFIRMED", "GST LUT is missing and IGST-paid export mode is unconfirmed.", "warn"));
  }
  if (!shipment.rcmc) {
    warnings.push(finding("RCMC_MISSING", "RCMC is not confirmed; council or FTA benefits may be unavailable.", "warn"));
  }

  const product = String(shipment.product || "").toLowerCase();
  const destination = String(shipment.destination || "").toLowerCase();

  if (product.includes("pharma") && destination.includes("usa")) {
    blockers.push(finding("US_FDA_DOCUMENTATION", "US FDA establishment and product-listing evidence is required for the US pharmaceutical shipment.", "block"));
  }
  if (product.includes("food") && destination.includes("usa")) {
    blockers.push(finding("US_FDA_FACILITY", "US FDA facility registration and shipment Prior Notice require confirmation.", "block"));
  }
  if (product.includes("garments") || product.includes("textile")) {
    warnings.push(finding("TEXTILE_ORIGIN_CHECK", "Origin and HS-code evidence should be confirmed before preferential claims.", "warn"));
  }

  if (!shipment.quantity || !shipment.unit) {
    unverifiable.push(finding("QUANTITY_UNIT_UNVERIFIED", "Shipment quantity or unit is unresolved.", "unverifiable"));
  }

  let finalVerdict = "CAN_SHIP_WITH_WARNINGS";
  if (blockers.length) finalVerdict = "BLOCKED";
  if (unverifiable.length && !blockers.length) finalVerdict = "UNVERIFIABLE";
  if (!blockers.length && !warnings.length && !unverifiable.length) finalVerdict = "READY_TO_FILE";

  return {
    id: crypto.randomUUID(),
    shipment_id: shipment.id,
    evaluated_at: new Date().toISOString(),
    ruleset_version: RULESET_VERSION,
    blockers,
    warnings,
    unverifiable_items: unverifiable,
    exposure_summary: [],
    final_verdict: finalVerdict
  };
}

export function calculatePenaltyExposure({ currency, contractValue, penaltyPercent, delayDays, obligationId, sourceReference }) {
  if ([contractValue, penaltyPercent, delayDays].some((value) => value === undefined || value === null || value === "")) {
    return null;
  }
  const base = BigInt(Math.round(Number(contractValue) * 100));
  const basis = BigInt(Math.round(Number(penaltyPercent) * 100));
  const days = BigInt(delayDays);
  const scaled = (base * basis * days) / 10000n;
  const amount = `${(scaled / 100n).toString()}.${(scaled % 100n).toString().padStart(2, "0")}`;
  return {
    id: crypto.randomUUID(),
    shipment_id: null,
    obligation_id: obligationId || null,
    currency,
    formula: "contract_value * penalty_percent / 100 * delay_days",
    amount,
    source_reference: sourceReference,
    exposure_type: "CONFIRMED_EXPOSURE",
    verification_status: "verified"
  };
}
