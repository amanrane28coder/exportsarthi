from datetime import datetime, timezone
from typing import Iterable
from uuid import UUID

from app.models import Finding, Shipment, Evaluation


RULESET_VERSION = "legacy-2026.1"

DESTINATIONS = {
    "uae": "the UAE",
    "united arab emirates": "the UAE",
    "usa": "the USA",
    "united states": "the USA",
    "germany": "Germany (EU)",
    "european union": "Germany (EU)",
    "uk": "the UK",
    "united kingdom": "the UK",
    "singapore": "Singapore",
    "australia": "Australia",
    "bangladesh": "Bangladesh",
}


def normalize_product(value: str) -> str:
    return value.strip().lower()


def normalize_destination(value: str) -> str:
    return value.strip().lower()


def evaluate_legacy_gate(shipment: Shipment) -> Evaluation:
    blockers: list[Finding] = []
    warnings: list[Finding] = []
    unverifiable: list[Finding] = []
    recommended: list[Finding] = []

    product = normalize_product(shipment.product_description)
    destination = normalize_destination(shipment.destination_country)

    if shipment.has_iec is False:
        blockers.append(Finding(code="IEC_MISSING", message="No IEC — the shipment cannot be exported.", severity="block", basis="Foreign Trade (Development & Regulation) Act · DGFT"))
    if shipment.has_iec is None:
        unverifiable.append(Finding(code="IEC_UNVERIFIED", message="IEC possession is unverified.", severity="unverifiable", basis="Foreign Trade (Development & Regulation) Act · DGFT"))
    if shipment.has_ad_code is False:
        blockers.append(Finding(code="AD_CODE_MISSING", message="AD Code is not registered at this port.", severity="block", basis="ICEGATE / Customs EDI practice"))
    if shipment.has_ad_code is None:
        unverifiable.append(Finding(code="AD_CODE_UNVERIFIED", message="Port-specific AD Code registration is unverified.", severity="unverifiable", basis="ICEGATE / Customs EDI practice"))
    if shipment.has_gst_lut is False and shipment.igst_paid is not True:
        warnings.append(Finding(code="GST_EXPORT_MODE_UNCONFIRMED", message="No GST LUT is on file and IGST-paid export mode is unconfirmed.", severity="warning", basis="CGST Rules, Rule 96A · GST on exports"))
    if shipment.has_gst_lut is None and shipment.igst_paid is None:
        unverifiable.append(Finding(code="GST_MODE_UNVERIFIED", message="GST LUT or IGST-paid export mode is unverified.", severity="unverifiable", basis="CGST Rules, Rule 96A · GST on exports"))
    if shipment.has_rcmc is False:
        warnings.append(Finding(code="RCMC_MISSING", message="No RCMC — council support and FTP benefit eligibility may be at risk.", severity="warning", basis="FTP 2023 · Handbook of Procedures"))

    if "pharm" in product and destination in {"usa", "united states"}:
        blockers.append(Finding(code="US_FDA_DRUG", message="US FDA establishment registration and product listing are required.", severity="block", basis="US FD&C Act · US FDA"))
    if "food" in product or "processed" in product or "agri" in product:
        blockers.append(Finding(code="FOOD_FSSAI", message="FSSAI central licence and lab reports require confirmation.", severity="block", basis="Food Safety and Standards Act, 2006 · FSSAI"))
        if destination in {"usa", "united states"}:
            blockers.append(Finding(code="US_FDA_FACILITY", message="US FDA facility registration and Prior Notice are required.", severity="block", basis="US FSMA · US FDA"))
    if "garm" in product or "textile" in product:
        if destination in {"germany", "european union"}:
            warnings.append(Finding(code="EU_TEXTILE_LABEL", message="EU textile fibre-composition labelling is applicable.", severity="warning", basis="EU Regulation 1007/2011"))
    if "electronic" in product or "engineering" in product:
        if destination in {"germany", "european union"}:
            blockers.append(Finding(code="EU_CONFORMITY_MARK", message="EU CE conformity evidence is required.", severity="block", basis="EU Machinery Regulation / LVD · EMC · RoHS"))
    if "chemical" in product:
        if destination in {"germany", "european union"}:
            warnings.append(Finding(code="EU_REACH_DATA", message="EU REACH substance data duties travel with the goods.", severity="warning", basis="EU REACH Regulation (EC) 1907/2006"))
    if "chemical" in product or "engineering" in product:
        warnings.append(Finding(code="SCOMET_CHECK", message="Confirm whether the item/specifications are controlled under SCOMET.", severity="warning", basis="FTP 2023 · SCOMET list"))

    if shipment.quantity is None or shipment.quantity_unit is None:
        unverifiable.append(Finding(code="QUANTITY_UNVERIFIED", message="Shipment quantity or unit is unresolved.", severity="unverifiable", basis="Canonical shipment quantity reconciliation"))

    if blockers:
        verdict = "not_ready"
    elif unverifiable:
        verdict = "needs_review"
    elif warnings:
        verdict = "ready_with_warnings"
    else:
        verdict = "ready_to_file"

    return Evaluation(
        shipment_id=shipment.id,
        evaluated_at=datetime.now(timezone.utc),
        ruleset_version=RULESET_VERSION,
        verdict=verdict,
        blockers=blockers,
        warnings=warnings,
        unverifiable_items=unverifiable,
        recommended_actions=recommended,
    )
