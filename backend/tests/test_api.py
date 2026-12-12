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
