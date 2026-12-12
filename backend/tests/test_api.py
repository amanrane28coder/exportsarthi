from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["database"] == "not_configured"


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
