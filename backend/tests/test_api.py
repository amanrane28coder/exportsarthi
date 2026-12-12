from datetime import date, datetime, timezone
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest

from app.main import app, repository
from app.models import Document, StatutoryRule


client = TestClient(app)


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "not_configured"
    assert response.json()["version"] == "0.2.0"
    assert response.json()["storage"] == "not_configured"


def test_create_and_evaluate_shipment():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Buyer",
        "product_description": "garments",
        "destination_country": "United Arab Emirates",
        "quantity": "5200",
        "quantity_unit": "pieces",
        "has_iec": True,
        "has_ad_code": False,
        "has_gst_lut": True,
        "has_rcmc": True,
    })
    assert created.status_code == 201
    shipment = created.json()

    evaluated = client.post(f"/api/v1/shipments/{shipment['id']}/evaluate")
    assert evaluated.status_code == 200
    assert evaluated.json()["verdict"] == "not_ready"


def test_evaluation_aggregates_confirmed_obligations_feasibility_and_tithi():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Integrated Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "hs_code": "610910",
        "quantity": "10",
        "quantity_unit": "pieces",
        "has_iec": True,
        "has_ad_code": True,
        "has_gst_lut": True,
        "has_rcmc": True,
    })
    shipment_id = created.json()["id"]
    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", b"Packaging must use export-grade cartons.", "text/plain")},
    )
    document_id = uploaded.json()["id"]
    history = client.get(
        f"/api/v1/shipments/{shipment_id}/vachan/amendments/history"
    ).json()
    assert any(item["document_id"] == document_id for item in history["versions"])
    obligation = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract"
    ).json()["candidate_obligations"][0]
    client.patch(
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/decision",
        json={"decision": "confirm"},
    )
    client.put(f"/api/v1/shipments/{shipment_id}/feasibility", json={
        "planning_date": "2026-01-01",
        "deadline": "2026-01-02",
        "tasks": [
            {"id": "packing", "name": "Packing", "duration_days": 5, "provenance": "USER_INPUT"},
        ],
    })

    evaluation = client.post(
        f"/api/v1/shipments/{shipment_id}/evaluate",
        json={"evaluation_date": "2026-02-01", "event_type": "shipment"},
    ).json()

    codes = {item["code"] for item in evaluation["unverifiable_items"]}
    blocker_codes = {item["code"] for item in evaluation["blockers"]}
    assert "CONFIRMED_OBLIGATION_UNVERIFIABLE" in codes
    assert "FEASIBILITY_INFEASIBLE" in blocker_codes
    assert evaluation["evaluation_date"] == "2026-02-01"
    assert evaluation["event_type"] == "shipment"
    assert evaluation["verdict"] == "not_ready"


def test_tithi_date_is_required_when_rules_exist():
    repository.add_statutory_rule(StatutoryRule(
        id="integration-date-required",
        rule_name="Integration test statutory evidence",
        jurisdiction="TEST",
        hs_code_scope=["6109"],
        destination_scope=["UAE"],
        effective_from=date(2026, 1, 1),
        source_url="https://example.invalid/integration-rule",
        notification_reference="SYNTHETIC-INTEGRATION-ONLY",
        verified_on=date(2026, 1, 1),
        requirement="Synthetic evidence requirement",
    ))
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Dated Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "hs_code": "610910",
        "quantity": "10",
        "has_iec": True,
        "has_ad_code": True,
        "has_gst_lut": True,
        "has_rcmc": True,
    })
    shipment_id = created.json()["id"]

    undated = client.post(f"/api/v1/shipments/{shipment_id}/evaluate").json()
    assert any(item["code"] == "TITHI_EVENT_DATE_REQUIRED" for item in undated["unverifiable_items"])

    dated = client.post(
        f"/api/v1/shipments/{shipment_id}/evaluate",
        json={"evaluation_date": "2026-02-01"},
    ).json()
    assert dated["evaluation_date"] == "2026-02-01"
    assert any(item["code"] == "TITHI_EVIDENCE_UNVERIFIED" for item in dated["unverifiable_items"])
    assert not any(item["code"] == "TITHI_EVENT_DATE_REQUIRED" for item in dated["unverifiable_items"])


def test_empty_tithi_catalogue_abstains_in_evaluation_and_replay(monkeypatch):
    monkeypatch.setattr(repository, "list_statutory_rules", lambda: [])
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Catalogue test buyer",
        "product_description": "synthetic fixture",
        "destination_country": "UAE",
    })
    shipment_id = created.json()["id"]

    evaluation = client.post(
        f"/api/v1/shipments/{shipment_id}/evaluate",
        json={"evaluation_date": "2026-02-01"},
    ).json()
    replay = client.post(
        f"/api/v1/shipments/{shipment_id}/tithi/replay",
        json={"event_date_from": "2026-01-01", "event_date_to": "2026-02-01"},
    ).json()

    assert evaluation["verdict"] != "ready_to_file"
    assert any(item["code"] == "TITHI_CATALOGUE_UNAVAILABLE" for item in evaluation["unverifiable_items"])
    assert replay["catalogue_status"] == "unavailable"
    assert replay["changes"] == []


def test_fulfilment_review_requires_exact_source_and_updates_readiness_graph():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Evidence Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "quantity": "10",
        "has_iec": True,
        "has_ad_code": True,
        "has_gst_lut": True,
        "has_rcmc": True,
    })
    shipment_id = created.json()["id"]
    po = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", b"Packaging must use export-grade cartons.", "text/plain")},
    )
    obligation = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{po.json()['id']}/extract"
    ).json()["candidate_obligations"][0]
    client.patch(
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/decision",
        json={"decision": "confirm"},
    )
    quotation = "cartons match export-grade packaging requirements."
    evidence_text = (
        "Inspector note: cartons match export-grade packaging requirements. "
        "Inspector confirmed: cartons match export-grade packaging requirements."
    )
    evidence = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "packing_list"},
        files={
            "file": (
                "inspection.txt",
                evidence_text.encode("utf-8"),
                "text/plain",
            )
        },
    )
    review_url = (
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/fulfilment-review"
    )

    invalid = client.post(review_url, json={
        "status": "satisfied",
        "evidence_document_id": evidence.json()["id"],
        "quoted_text": "The cartons were inspected and approved.",
    })
    assert invalid.status_code == 422
    still_unverifiable = client.get(
        f"/api/v1/shipments/{shipment_id}/obligations"
    ).json()["items"][0]
    assert still_unverifiable["fulfilment_status"] == "unverifiable"

    ambiguous = client.post(review_url, json={
        "status": "satisfied",
        "evidence_document_id": evidence.json()["id"],
        "quoted_text": quotation,
    })
    assert ambiguous.status_code == 409
    start = evidence_text.index(quotation)
    reviewed = client.post(review_url, json={
        "status": "satisfied",
        "evidence_document_id": evidence.json()["id"],
        "quoted_text": quotation,
        "start_character": start,
        "end_character": start + len(quotation),
        "reviewer_note": "Checked against the packing evidence.",
    })
    assert reviewed.status_code == 200
    obligation_data = reviewed.json()
    assert obligation_data["fulfilment_status"] == "satisfied"
    assert obligation_data["fulfilment_evidence"]["quoted_text"] == quotation
    assert obligation_data["fulfilment_reviewed_at"]
    assert len(obligation_data["fulfilment_reviews"]) == 1
    evaluation = client.post(f"/api/v1/shipments/{shipment_id}/evaluate").json()
    assert not any(
        item["code"] == "CONFIRMED_OBLIGATION_UNVERIFIABLE"
        for item in evaluation["unverifiable_items"]
    )
    graph = client.get(f"/api/v1/shipments/{shipment_id}/impact-graph").json()
    assert any(edge["relationship"] == "supports_fulfilment" for edge in graph["edges"])

    corrected = client.post(review_url, json={
        "status": "unsatisfied",
        "evidence_document_id": evidence.json()["id"],
        "quoted_text": quotation,
        "start_character": start,
        "end_character": start + len(quotation),
        "reviewer_note": "Correction after second review.",
    }).json()
    assert corrected["fulfilment_status"] == "unsatisfied"
    assert [item["status"] for item in corrected["fulfilment_reviews"]] == [
        "satisfied",
        "unsatisfied",
    ]
    corrected_evaluation = client.post(
        f"/api/v1/shipments/{shipment_id}/evaluate"
    ).json()
    assert any(
        item["code"] == "CONFIRMED_OBLIGATION_UNSATISFIED"
        for item in corrected_evaluation["blockers"]
    )


def test_upload_extract_and_decide_obligation():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Vachan Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "quantity": "5200",
        "quantity_unit": "pieces",
    })
    shipment_id = created.json()["id"]

    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", b"Quantity: 5,200 pieces in one lot. No partial shipment permitted.", "text/plain")},
    )
    assert uploaded.status_code == 201
    document_id = uploaded.json()["id"]

    extracted = client.post(f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract")
    assert extracted.status_code == 200
    obligation = extracted.json()["candidate_obligations"][0]
    assert obligation["confirmation_status"] == "proposed"
    assert obligation["source"]["quoted_text"] == "Quantity: 5,200 pieces in one lot."

    repeated = client.post(f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract")
    repeated_ids = {item["id"] for item in repeated.json()["candidate_obligations"]}
    original_ids = {item["id"] for item in extracted.json()["candidate_obligations"]}
    assert repeated_ids == original_ids

    decision = client.patch(
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/decision",
        json={"decision": "confirm"},
    )
    assert decision.status_code == 200
    assert decision.json()["confirmation_status"] == "confirmed"


def test_legacy_xls_upload_is_retained_without_claiming_extraction():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Format Review Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
    })
    shipment_id = created.json()["id"]
    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("order.xls", b"synthetic legacy workbook", "application/vnd.ms-excel")},
    )
    assert uploaded.status_code == 201

    extracted = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{uploaded.json()['id']}/extract"
    )
    assert extracted.status_code == 200
    assert extracted.json()["status"] == "unsupported_format"
    assert extracted.json()["facts"] == []
    assert extracted.json()["candidate_obligations"] == []
    assert "no facts were inferred" in extracted.json()["warnings"][0]
    workspace = client.get(
        f"/api/v1/shipments/{shipment_id}/workspace"
    ).json()
    document = next(
        item for item in workspace["documents"] if item["id"] == uploaded.json()["id"]
    )
    assert document["processing_status"] == "needs_review"
    assert client.get(
        f"/api/v1/shipments/{shipment_id}/obligations"
    ).json()["items"] == []


def test_upload_rejects_unknown_file_types_with_supported_format_guidance():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Unsupported Format Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
    })
    response = client.post(
        f"/api/v1/shipments/{created.json()['id']}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("unsupported.pptx", b"not supported", "application/vnd.ms-powerpoint")},
    )

    assert response.status_code == 415
    assert response.json()["detail"]["error"] == "unsupported_document"
    assert "TXT, CSV, EML, PDF, DOCX, XLS, and XLSX" in response.json()["detail"]["message"]


def test_unsupported_documents_cannot_be_used_as_fulfilment_evidence():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Evidence Format Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
    })
    shipment_id = created.json()["id"]
    source_upload = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={
            "file": (
                "order.txt",
                b"Quantity: 5,200 pieces in one lot.",
                "text/plain",
            )
        },
    )
    obligation = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{source_upload.json()['id']}/extract"
    ).json()["candidate_obligations"][0]
    client.patch(
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/decision",
        json={"decision": "confirm"},
    )

    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "invoice"},
        files={"file": ("evidence.xls", b"synthetic legacy workbook", "application/vnd.ms-excel")},
    )
    response = client.post(
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/fulfilment-review",
        json={
            "status": "satisfied",
            "evidence_document_id": uploaded.json()["id"],
            "quoted_text": "verified",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["error"] == "evidence_extraction_unavailable"


def test_confirmed_amendment_supersedes_only_unambiguous_prior():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Amendment Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "quantity": "100",
        "quantity_unit": "pieces",
    })
    shipment_id = created.json()["id"]

    original_upload = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", b"Delivery date is 10 June.", "text/plain")},
    )
    original_id = original_upload.json()["id"]
    original_extraction = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{original_id}/extract"
    ).json()
    original_obligation = original_extraction["candidate_obligations"][0]
    client.patch(
        f"/api/v1/shipments/{shipment_id}/obligations/{original_obligation['id']}/decision",
        json={"decision": "confirm"},
    )

    amendment_upload = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "buyer_email"},
        files={"file": ("amendment.eml", b"Amendment: Revised delivery date is 15 June.", "message/rfc822")},
    )
    amendment_id = amendment_upload.json()["id"]
    extraction = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{amendment_id}/extract"
    )
    assert extraction.status_code == 200
    workspace = client.get(
        f"/api/v1/shipments/{shipment_id}/workspace"
    ).json()
    amendment_document = next(
        item for item in workspace["documents"] if item["id"] == amendment_id
    )
    assert amendment_document["processing_status"] == "needs_review"
    amendment = client.get(f"/api/v1/shipments/{shipment_id}/amendments").json()["items"][0]
    assert amendment["candidate_supersession"] == original_obligation["id"]
    assert amendment["resolution_status"] == "proposed"

    resolved = client.post(
        f"/api/v1/shipments/{shipment_id}/amendments/{amendment['id']}/resolve",
        json={
            "decision": "confirm_supersession",
            "reviewer_note": "Verified against the buyer's revised email.",
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["reevaluation_required"] is True
    assert f"obligation:{original_obligation['id']}" in resolved.json()["impacted_node_ids"]
    assert resolved.json()["impact_graph"]["edges"]
    obligations = client.get(f"/api/v1/shipments/{shipment_id}/obligations").json()["items"]
    statuses = {item["id"]: item["confirmation_status"] for item in obligations}
    assert statuses[original_obligation["id"]] == "superseded"
    replacement_id = extraction.json()["candidate_obligations"][0]["id"]
    assert statuses[replacement_id] == "confirmed"
    audit_events = client.get(
        f"/api/v1/shipments/{shipment_id}/audit-events"
    ).json()["items"]
    amendment_event = next(
        event for event in audit_events if event["event_type"] == "amendment_resolved"
    )
    assert amendment_event["new_value"]["reviewer_note"] == (
        "Verified against the buyer's revised email."
    )


def test_ambiguous_amendment_cannot_auto_supersede():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Conflict Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "quantity": "100",
        "quantity_unit": "pieces",
    })
    shipment_id = created.json()["id"]

    for filename, text in [
        ("po1.txt", b"Delivery date is 10 June."),
        ("po2.txt", b"Delivery date is 11 June."),
    ]:
        uploaded = client.post(
            f"/api/v1/shipments/{shipment_id}/documents",
            data={"document_type": "purchase_order"},
            files={"file": (filename, text, "text/plain")},
        )
        doc_id = uploaded.json()["id"]
        candidate = client.post(
            f"/api/v1/shipments/{shipment_id}/documents/{doc_id}/extract"
        ).json()["candidate_obligations"][0]
        client.patch(
            f"/api/v1/shipments/{shipment_id}/obligations/{candidate['id']}/decision",
            json={"decision": "confirm"},
        )

    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "buyer_email"},
        files={"file": ("amendment.eml", b"Amendment: Revised delivery date is 15 June.", "message/rfc822")},
    )
    doc_id = uploaded.json()["id"]
    client.post(f"/api/v1/shipments/{shipment_id}/documents/{doc_id}/extract")
    amendment = client.get(f"/api/v1/shipments/{shipment_id}/amendments").json()["items"][0]
    assert amendment["candidate_supersession"] is None
    assert amendment["resolution_status"] == "needs_review"
    response = client.post(
        f"/api/v1/shipments/{shipment_id}/amendments/{amendment['id']}/resolve",
        json={"decision": "confirm_supersession"},
    )
    assert response.status_code == 409


def test_feasibility_endpoint_persists_user_provided_schedule():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Schedule Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
    })
    shipment_id = created.json()["id"]
    plan = {
        "planning_date": "2026-01-01",
        "deadline": "2026-01-10",
        "tasks": [
            {"id": "production", "name": "Production", "duration_days": 4, "provenance": "USER_INPUT"},
            {"id": "testing", "name": "Testing", "duration_days": 2, "provenance": "VERIFIED", "depends_on": ["production"]},
        ],
    }
    saved = client.put(f"/api/v1/shipments/{shipment_id}/feasibility", json=plan)
    assert saved.status_code == 200
    assert saved.json()["status"] == "feasible"
    assert saved.json()["critical_path"] == ["production", "testing"]
    fetched = client.get(f"/api/v1/shipments/{shipment_id}/feasibility")
    assert fetched.json() == saved.json()


def test_tithi_replay_uses_effective_date_and_retains_source_reference():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Tithi Buyer",
        "product_description": "synthetic test shipment",
        "destination_country": "UAE",
        "hs_code": "610910",
        "quantity": "10",
        "quantity_unit": "pieces",
        "has_iec": True,
        "has_ad_code": True,
        "has_gst_lut": True,
        "has_rcmc": True,
    })
    shipment_id = created.json()["id"]
    repository.add_statutory_rule(StatutoryRule(
        id=f"synthetic-api-{shipment_id}",
        rule_name="Synthetic test-only rule",
        jurisdiction="TEST",
        hs_code_scope=["6109"],
        destination_scope=["UAE"],
        effective_from="2026-01-01",
        effective_to="2026-12-31",
        source_url="https://example.invalid/test-only",
        notification_reference="SYNTHETIC-TEST-ONLY",
        verified_on="2026-01-01",
        requirement="Synthetic evidence requirement",
        evidence_required=["test_document"],
        source_status="verified",
    ))

    response = client.post(
        f"/api/v1/shipments/{shipment_id}/tithi/replay",
        json={"event_date_from": "2025-12-31", "event_date_to": "2026-01-01", "event_type": "shipment"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["changes"][0]["change"] == "newly_applicable"
    assert result["evaluation_after"]["verdict"] == "needs_review"
    tithi_finding = next(
        item for item in result["evaluation_after"]["unverifiable_items"]
        if item["code"] == "TITHI_EVIDENCE_UNVERIFIED"
        and "Synthetic test-only rule" in item["message"]
    )
    assert tithi_finding["basis"].startswith("SYNTHETIC-TEST-ONLY")


def test_money_at_risk_prices_only_confirmed_source_clause():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Money Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "currency": "USD",
        "contract_value": "21000",
    })
    shipment_id = created.json()["id"]
    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={
            "file": (
                "penalty.txt",
                b"Penalty: 1% per day of contract value for late delivery.",
                "text/plain",
            )
        },
    )
    document_id = uploaded.json()["id"]
    extraction = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract"
    ).json()
    obligation = extraction["candidate_obligations"][0]
    assert obligation["obligation_type"] == "financial"

    unconfirmed = client.post(
        f"/api/v1/shipments/{shipment_id}/exposures",
        json={"obligation_id": obligation["id"], "delay_days": 2},
    )
    assert unconfirmed.status_code == 409

    client.patch(
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/decision",
        json={"decision": "confirm"},
    )
    priced = client.post(
        f"/api/v1/shipments/{shipment_id}/exposures",
        json={"obligation_id": obligation["id"], "delay_days": 2},
    )
    assert priced.status_code == 201
    assert priced.json()["amount"] == "420.00"
    assert priced.json()["exposure_type"] == "confirmed_exposure"
    workspace = client.get(f"/api/v1/shipments/{shipment_id}/workspace").json()
    assert workspace["evaluation"]["exposure_summary"]["totals_by_currency"]["USD"] == "420.00"


def test_incomplete_confirmed_penalty_clause_is_recorded_unpriced():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Unpriced Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "currency": "USD",
        "contract_value": "21000",
    })
    shipment_id = created.json()["id"]
    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", b"Late delivery may incur a penalty.", "text/plain")},
    )
    document_id = uploaded.json()["id"]
    obligation = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract"
    ).json()["candidate_obligations"][0]
    client.patch(
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/decision",
        json={"decision": "confirm"},
    )
    exposure = client.post(
        f"/api/v1/shipments/{shipment_id}/exposures",
        json={"obligation_id": obligation["id"], "delay_days": 2},
    )
    assert exposure.status_code == 201
    assert exposure.json()["exposure_type"] == "unpriced_risk"
    assert exposure.json()["amount"] is None
    evaluation = client.post(f"/api/v1/shipments/{shipment_id}/evaluate").json()
    assert any(item["code"] == "UNPRICED_CONTRACTUAL_RISK" for item in evaluation["warnings"])


def test_timing_obligation_cannot_be_priced_as_a_penalty():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Timing-only Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
        "currency": "USD",
        "contract_value": "21000",
    })
    shipment_id = created.json()["id"]
    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", b"Deliver the goods by 10 June.", "text/plain")},
    )
    document_id = uploaded.json()["id"]
    obligation = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract"
    ).json()["candidate_obligations"][0]
    client.patch(
        f"/api/v1/shipments/{shipment_id}/obligations/{obligation['id']}/decision",
        json={"decision": "confirm"},
    )

    response = client.post(
        f"/api/v1/shipments/{shipment_id}/exposures",
        json={
            "obligation_id": obligation["id"],
            "delay_days": 3,
            "terms": {
                "penalty_type": "daily_percentage",
                "currency": "USD",
                "base": "contract_value",
                "rate_percent_per_day": "1",
                "reviewer_id": "test-reviewer",
            },
        },
    )

    assert response.status_code == 422
    assert response.json()["detail"]["error"] == "not_penalty_clause"
    assert client.get(f"/api/v1/shipments/{shipment_id}/exposures").json()["items"] == []


def test_legacy_uploaded_documents_are_adopted_without_duplicate_extraction():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Previously Uploaded Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
    })
    shipment = created.json()
    shipment_id = shipment["id"]
    document = Document(
        id=uuid4(),
        document_type="purchase_order",
        filename="legacy-po.txt",
        mime_type="text/plain",
        processing_status="uploaded",
        uploaded_at=datetime.now(timezone.utc),
    )
    repository.add_document_with_content(
        UUID(shipment_id),
        document,
        b"Packaging must use export-grade cartons.",
    )

    listed = client.get(
        f"/api/v1/shipments/{shipment_id}/vachan/documents"
    ).json()
    assert any(item["document"]["id"] == str(document.id) for item in listed)
    history = client.get(
        f"/api/v1/shipments/{shipment_id}/vachan/amendments/history"
    ).json()
    assert any(item["document_id"] == str(document.id) for item in history["versions"])

    first = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{document.id}/extract"
    ).json()
    second = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{document.id}/extract"
    ).json()
    assert first["candidate_obligations"][0]["id"] == second["candidate_obligations"][0]["id"]


def test_impact_graph_includes_real_document_obligation_and_task_nodes():
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Graph Buyer",
        "product_description": "garments",
        "destination_country": "UAE",
    })
    shipment_id = created.json()["id"]
    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", b"Packaging must use export-grade cartons.", "text/plain")},
    )
    document_id = uploaded.json()["id"]
    client.post(f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract")
    client.put(f"/api/v1/shipments/{shipment_id}/feasibility", json={
        "planning_date": "2026-01-01",
        "deadline": "2026-01-20",
        "tasks": [
            {"id": "packing", "name": "Packing", "duration_days": 2, "provenance": "USER_INPUT"},
        ],
    })

    response = client.get(f"/api/v1/shipments/{shipment_id}/impact-graph")
    assert response.status_code == 200
    graph_data = response.json()
    node_types = {node["type"] for node in graph_data["nodes"]}
    assert {"shipment", "document", "obligation", "milestone", "evaluation"} <= node_types
    assert any(edge["relationship"] == "supports" for edge in graph_data["edges"])
