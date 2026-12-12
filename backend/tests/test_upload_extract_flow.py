"""Regression: PO upload -> extract must not 404 in DEMO_MODE.

The Vachan service was rebuilt per request; its in-memory processing
state was lost between upload and extract, so extraction 404'd and the
UI appeared to buffer forever.
"""

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)

PO_TEXT = (
    "Purchase Order PO-2026-001. Buyer orders 5,000 pcs cotton t-shirts "
    "at USD 4.20 per piece FOB Nhava Sheva. Latest shipment date "
    "20 December 2026. A penalty of 0.5% per day applies for late delivery."
)


def _shipment_id() -> str:
    response = client.post(
        "/api/v1/shipments",
        json={
            "buyer_name": "Test Buyer",
            "product_description": "Cotton t-shirts",
            "destination_country": "UAE",
            "hs_code": "610910",
            "quantity": "5000",
            "quantity_unit": "pieces",
        },
    )
    assert response.status_code in (200, 201), response.text
    return response.json()["id"]


def test_vachan_upload_then_extract_demo_mode() -> None:
    shipment_id = _shipment_id()
    upload = client.post(
        f"/api/v1/shipments/{shipment_id}/vachan/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", PO_TEXT.encode(), "text/plain")},
    )
    assert upload.status_code in (200, 201), upload.text
    document_id = upload.json()["document"]["id"]

    extract = client.post(
        f"/api/v1/shipments/{shipment_id}/vachan/documents/{document_id}/extract"
    )
    assert extract.status_code == 200, extract.text
    assert extract.json()["status"] in {"extracted", "needs_review"}


def test_main_upload_then_extract_demo_mode() -> None:
    shipment_id = _shipment_id()
    upload = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("po.txt", PO_TEXT.encode(), "text/plain")},
    )
    assert upload.status_code == 201, upload.text
    document_id = upload.json()["id"]

    extract = client.post(
        f"/api/v1/shipments/{shipment_id}/documents/{document_id}/extract"
    )
    assert extract.status_code == 200, extract.text
    assert extract.json()["candidate_obligations"]
