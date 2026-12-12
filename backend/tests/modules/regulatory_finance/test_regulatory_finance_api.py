from datetime import datetime, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

import app.main as main
from app.models import Document, Obligation, Shipment, SourceReference
from app.repository import InMemoryRepository


@pytest.fixture
def api(monkeypatch):
    repository = InMemoryRepository()
    monkeypatch.setattr(main, "repository", repository)
    return TestClient(main.app), repository


def create_shipment(repository, *, hs_code="03061610", destination="UAE"):
    now = datetime.now(timezone.utc)
    shipment = Shipment(
        id=uuid4(),
        buyer_name="Regulatory finance fixture",
        product_description="Accelerated freeze dried product",
        hs_code=hs_code,
        destination_country=destination,
        currency="USD",
        contract_value="10000.25",
        created_at=now,
        updated_at=now,
    )
    repository.create_shipment(shipment)
    return shipment


def add_confirmed_clause(repository, shipment, clause):
    now = datetime.now(timezone.utc)
    document = Document(
        id=uuid4(),
        document_type="purchase_order",
        filename="buyer-clause.txt",
        mime_type="text/plain",
        processing_status="uploaded",
        uploaded_at=now,
    )
    repository.add_document_with_content(shipment.id, document, clause.encode("utf-8"))
    source = SourceReference(
        document_id=str(document.id),
        start_character=0,
        end_character=len(clause),
        quoted_text=clause,
    )
    obligation = Obligation(
        obligation_type="penalty",
        requirement=clause,
        severity="warning",
        source=source,
        confirmation_status="confirmed",
    )
    repository.add_obligation(shipment.id, obligation)
    return obligation


def test_notification_import_requires_official_host_and_human_approval(api):
    client, repository = api
    shipment = create_shipment(repository)
    payload = {
        "id": "test-notification-2026",
        "rule_family_id": "test-notification-family",
        "rule_name": "Test effective-dated export rule",
        "jurisdiction": "India",
        "hs_code_scope": ["0306"],
        "destination_scope": ["UAE"],
        "publication_date": "2026-09-10",
        "effective_from": None,
        "effective_to": "2026-12-31",
        "source_url": "https://content.dgft.gov.in/notification.pdf",
        "notification_reference": "DGFT test notification 10/2026",
        "verified_on": "2026-09-10",
        "requirement": "Provide the source-backed test certificate.",
        "conditions": ["Applies to HS 0306 for UAE"],
        "evidence_required": ["test_certificate"],
        "source_excerpt": "Test source excerpt from a primary notification.",
    }

    rejected = client.post(
        "/api/v1/regulatory/notifications/import",
        json={**payload, "source_url": "https://dgft.gov.in.attacker.example/notification.pdf"},
    )
    assert rejected.status_code == 422

    imported = client.post("/api/v1/regulatory/notifications/import", json=payload)
    assert imported.status_code == 201
    assert imported.json()["source_status"] == "unverified"
    assert imported.json()["review_status"] == "proposed"

    duplicate = client.post("/api/v1/regulatory/notifications/import", json=payload)
    assert duplicate.status_code == 409
    assert len([rule for rule in repository.list_statutory_rules() if rule.id == payload["id"]]) == 1

    reused_id = client.post(
        "/api/v1/regulatory/notifications/import",
        json={**payload, "notification_reference": "Different notification using same ID"},
    )
    assert reused_id.status_code == 409

    rule_id = payload["id"]
    unverified = client.post(
        f"/api/v1/regulatory/rules/{rule_id}/review",
        json={"decision": "approve", "reviewer_id": "reviewer-1"},
    )
    assert unverified.status_code == 422

    stale_source = client.post(
        f"/api/v1/regulatory/rules/{rule_id}/review",
        json={
            "decision": "approve",
            "reviewer_id": "reviewer-1",
            "source_verified": True,
            "source_status": "stale",
            "effective_from": "2026-10-01",
        },
    )
    assert stale_source.status_code == 422

    approved = client.post(
        f"/api/v1/regulatory/rules/{rule_id}/review",
        json={
            "decision": "approve",
            "reviewer_id": "reviewer-1",
            "source_verified": True,
            "effective_from": "2026-10-01",
            "conditions": ["Applies to HS 0306 for UAE", "Certificate required"],
        },
    )
    assert approved.status_code == 200
    assert approved.json()["rule"]["review_status"] == "approved"
    assert approved.json()["rule"]["reviewer_id"] == "reviewer-1"
    assert [item["shipment_id"] for item in approved.json()["affected_shipments"]] == [str(shipment.id)]

    versions = client.get(f"/api/v1/regulatory/rules/{rule_id}/versions")
    assert versions.status_code == 200
    assert versions.json()["items"][0]["version_number"] == 1

    replay = client.post(
        f"/api/v1/shipments/{shipment.id}/tithi/replay",
        json={"event_date_from": "2026-09-30", "event_date_to": "2026-10-01", "event_type": "shipment"},
    )
    change = next(item for item in replay.json()["changes"] if item["rule_id"] == rule_id)
    assert change["change"] == "newly_applicable"
    assert change["explanation"]["source_url"] == payload["source_url"]
    assert change["explanation"]["conditions"] == ["Applies to HS 0306 for UAE", "Certificate required"]


def test_incentive_schedule_must_be_reviewed_and_stacking_is_not_assumed(api):
    client, repository = api
    shipment = create_shipment(repository)
    request = {
        "scheme": "RoDTEP",
        "event_date": "2026-12-01",
        "export_type": "DTA",
        "fob_value_inr": "100000",
        "quantity_kg": "10",
        "other_schemes": [],
    }
    proposal = client.post(
        f"/api/v1/shipments/{shipment.id}/exposures/incentives",
        json=request,
    )
    assert proposal.status_code == 201
    assert proposal.json()["exposure_type"] == "unverified_incentive"
    assert proposal.json()["amount"] is None

    schedule_id = "dgft-appendix-4r-03061610-2024"
    review = client.post(
        f"/api/v1/regulatory/incentive-schedules/{schedule_id}/review",
        json={
            "decision": "approve",
            "reviewer_id": "reviewer-1",
            "source_verified": True,
            "reviewer_note": "Checked Appendix 4R and continuation notification.",
        },
    )
    assert review.status_code == 200
    assert review.json()["review_status"] == "approved"

    priced = client.post(
        f"/api/v1/shipments/{shipment.id}/exposures/incentives",
        json=request,
    )
    assert priced.status_code == 201
    assert priced.json()["exposure_type"] == "verified_incentive"
    assert priced.json()["amount"] == "690.00"
    assert priced.json()["currency"] == "INR"
    assert priced.json()["notification_reference"].startswith("DGFT Notification No. 32")
    assert priced.json()["source_url"].endswith("Appendix+4R+wef+10th+October+2024.pdf")

    stacked = client.post(
        f"/api/v1/shipments/{shipment.id}/exposures/incentives",
        json={**request, "other_schemes": ["RoSCTL"]},
    )
    assert stacked.status_code == 201
    assert stacked.json()["exposure_type"] == "unverified_incentive"
    assert stacked.json()["amount"] is None

    wrong_currency_or_scope = client.post(
        f"/api/v1/shipments/{shipment.id}/exposures/incentives",
        json={**request, "event_date": "2027-01-01"},
    )
    assert wrong_currency_or_scope.status_code == 201
    assert wrong_currency_or_scope.json()["exposure_type"] == "not_eligible"


def test_incentive_schedule_import_is_official_host_checked_and_review_gated(api):
    client, _ = api
    sources = client.get("/api/v1/regulatory/sources")
    assert sources.status_code == 200
    assert {item["id"] for item in sources.json()["items"]} >= {"dgft", "cbic", "rbi"}

    schedule = {
        "id": "test-incentive-schedule",
        "scheme": "Duty Drawback",
        "hs_code_scope": ["0306"],
        "destination_scope": [],
        "eligible_export_types": ["DTA"],
        "effective_from": "2026-01-01",
        "effective_to": None,
        "publication_date": "2025-12-01",
        "notification_reference": "CBIC test schedule",
        "source_url": "https://www.cbic.gov.in/notifications/test.pdf",
        "supporting_source_urls": [],
        "source_excerpt": "Test schedule source excerpt.",
        "unit": "kg",
        "currency": "INR",
        "rate_percent": "1.25",
        "cap_per_unit": None,
        "exclusions": [],
        "excluded_schemes": [],
        "stackable_with": [],
        "verified_on": "2026-01-01",
        "source_status": "verified",
        "review_status": "approved",
        "reviewer_id": "untrusted-client-claim",
    }

    rejected_source = client.post(
        "/api/v1/regulatory/incentive-schedules",
        json={**schedule, "source_url": "https://cbic.gov.in.attacker.example/test.pdf"},
    )
    assert rejected_source.status_code == 422

    imported = client.post("/api/v1/regulatory/incentive-schedules", json=schedule)
    assert imported.status_code == 201
    assert imported.json()["source_status"] == "unverified"
    assert imported.json()["review_status"] == "proposed"
    assert imported.json()["reviewer_id"] is None

    duplicate = client.post("/api/v1/regulatory/incentive-schedules", json=schedule)
    assert duplicate.status_code == 409


def test_typed_penalty_applies_grace_cap_currency_and_exact_source(api):
    client, repository = api
    shipment = create_shipment(repository)
    clause = "Late-delivery penalty is subject to buyer review."
    obligation = add_confirmed_clause(repository, shipment, clause)
    response = client.post(
        f"/api/v1/shipments/{shipment.id}/exposures",
        json={
            "obligation_id": str(obligation.id),
            "delay_days": 5,
            "terms": {
                "penalty_type": "daily_percentage",
                "currency": "USD",
                "base": "contract_value",
                "rate_percent_per_day": "50",
                "grace_period_days": 1,
                "cap_amount": "1000",
                "reviewer_id": "reviewer-2",
                "reviewer_note": "Terms checked against the confirmed clause.",
            },
        },
    )
    assert response.status_code == 201
    assert response.json()["exposure_type"] == "confirmed_exposure"
    assert response.json()["amount"] == "1000.00"
    assert response.json()["currency"] == "USD"
    assert response.json()["source"]["quoted_text"] == clause
    assert response.json()["calculation_provenance"] == "HUMAN_REVIEW: reviewer-2"


def test_typed_penalty_rejects_missing_delay_and_combines_multiple_clauses(api):
    client, repository = api
    shipment = create_shipment(repository)
    first = add_confirmed_clause(repository, shipment, "Late-delivery fixed penalty clause.")
    incomplete = client.post(
        f"/api/v1/shipments/{shipment.id}/exposures",
        json={
            "obligation_id": str(first.id),
            "terms": {
                "penalty_type": "daily_percentage",
                "currency": "USD",
                "base": "contract_value",
                "rate_percent_per_day": "1",
                "reviewer_id": "reviewer-1",
            },
        },
    )
    assert incomplete.status_code == 422
    assert incomplete.json()["detail"]["error"] == "incomplete_penalty_inputs"

    second = add_confirmed_clause(repository, shipment, "Documentary fixed penalty clause.")
    combined = client.post(
        f"/api/v1/shipments/{shipment.id}/exposures",
        json={
            "obligation_id": str(first.id),
            "interaction": "additive",
            "terms": {
                "penalty_type": "fixed",
                "currency": "USD",
                "fixed_amount": "100.25",
                "reviewer_id": "reviewer-1",
            },
            "additional_clauses": [{
                "obligation_id": str(second.id),
                "terms": {
                    "penalty_type": "documentary",
                    "currency": "USD",
                    "fixed_amount": "49.75",
                    "reviewer_id": "reviewer-2",
                },
            }],
        },
    )
    assert combined.status_code == 201
    assert combined.json()["amount"] == "150.00"
    assert len(combined.json()["supporting_sources"]) == 2
