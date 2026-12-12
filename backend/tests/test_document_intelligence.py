import io
import json
from datetime import datetime, timezone
from uuid import uuid4

import docx
import httpx
import openpyxl
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app.main as main
from app.ai.base import (
    AIProviderConfigurationError,
    AIProviderResponseError,
    AIProviderTransientError,
    ExtractedSegment,
    StructuredExtractionPayload,
    StructuredFactProposal,
    StructuredObligationProposal,
)
from app.ai.factory import build_ai_provider
from app.ai.nvidia import NvidiaProvider
from app.config import Settings
from app.models import Document, Shipment
from app.persistence import PostgresRepository, metadata
from tests.test_persistence import repository_for_test


def _build_digital_pdf(pages: list[str]) -> bytes:
    """Create a minimal valid PDF with embedded text on each page."""
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_placeholder_id = add_obj(b"")  # replaced below
    page_ids: list[int] = []

    for text in pages:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        lines = escaped.splitlines() or [escaped]
        stream_cmds = ["BT", "/F1 11 Tf", "50 740 Td"]
        for idx, line in enumerate(lines):
            if idx > 0:
                stream_cmds.append("0 -14 Td")
            stream_cmds.append(f"({line}) Tj")
        stream_cmds.append("ET")
        stream_bytes = "\n".join(stream_cmds).encode("latin-1")
        content_id = add_obj(
            f"<< /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream"
        )
        page_id = add_obj(
            f"<< /Type /Page /Parent {pages_placeholder_id} 0 R "
            f"/MediaBox [0 0 612 792] /Resources << /Font << /F1 {font_id} 0 R >> >> "
            f"/Contents {content_id} 0 R >>".encode("ascii")
        )
        page_ids.append(page_id)

    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[pages_placeholder_id - 1] = (
        f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode("ascii")
    )
    catalog_id = add_obj(f"<< /Type /Catalog /Pages {pages_placeholder_id} 0 R >>".encode("ascii"))

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offsets = [0]
    for idx, obj in enumerate(objects, start=1):
        offsets.append(buf.tell())
        buf.write(f"{idx} 0 obj\n".encode("ascii"))
        buf.write(obj)
        buf.write(b"\nendobj\n")
    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return buf.getvalue()


def _build_scanned_pdf() -> bytes:
    image = Image.new("RGB", (400, 200), "white")
    buf = io.BytesIO()
    image.save(buf, format="PDF")
    return buf.getvalue()


def _build_docx_bytes(paragraphs: list[str], table_rows: list[list[str]]) -> bytes:
    doc = docx.Document()
    for para in paragraphs:
        doc.add_paragraph(para)
    if table_rows:
        table = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for r_idx, row in enumerate(table_rows):
            for c_idx, cell in enumerate(row):
                table.cell(r_idx, c_idx).text = cell
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _build_xlsx_bytes(sheets: dict[str, list[list[object]]]) -> bytes:
    wb = openpyxl.Workbook()
    first = True
    for name, rows in sheets.items():
        ws = wb.active if first else wb.create_sheet(title=name)
        ws.title = name
        first = False
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _create_shipment_and_upload(client: TestClient, filename: str, content: bytes, mime_type: str, doc_type: str = "purchase_order"):
    created = client.post("/api/v1/shipments", json={
        "buyer_name": "Al Noor Trading LLC",
        "product_description": "Cotton T-shirts",
        "destination_country": "UAE",
    })
    assert created.status_code == 201
    shipment_id = created.json()["id"]
    uploaded = client.post(
        f"/api/v1/shipments/{shipment_id}/documents",
        data={"document_type": doc_type},
        files={"file": (filename, content, mime_type)},
    )
    assert uploaded.status_code == 201
    return shipment_id, uploaded.json()["id"]


def test_nvidia_provider_factory_and_configuration():
    assert build_ai_provider(Settings(_env_file=None, ai_provider="none")) is None
    with pytest.raises(AIProviderConfigurationError):
        build_ai_provider(Settings(_env_file=None, ai_provider="nvidia", ai_provider_api_key=""))
    provider = build_ai_provider(Settings(
        _env_file=None,
        ai_provider="NVIDIA",
        ai_provider_api_key="nvapi-test-placeholder",
        ai_model="nvidia/nemotron-3-nano-30b-a3b",
    ))
    assert isinstance(provider, NvidiaProvider)
    assert provider.model == "nvidia/nemotron-3-nano-30b-a3b"


def test_nvidia_provider_retries_transient_errors_and_rejects_invalid_json():
    attempts = {"count": 0}

    def retry_handler(request: httpx.Request) -> httpx.Response:
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, json={"error": {"message": "temporary overload"}})
        return httpx.Response(200, json={
            "choices": [{
                "message": {
                    "content": json.dumps({
                        "facts": [{
                            "field_name": "incoterm",
                            "proposed_value": "FOB Nhava Sheva",
                            "confidence": 0.95,
                            "quoted_text": "Incoterm: FOB Nhava Sheva.",
                            "page_number": 1,
                        }],
                        "obligations": [],
                        "warnings": [],
                    })
                }
            }]
        })

    client = httpx.Client(transport=httpx.MockTransport(retry_handler))
    provider = NvidiaProvider(
        api_key="nvapi-test",
        max_retries=2,
        backoff_seconds=0.0,
        client=client,
    )
    result = provider.extract_document(
        filename="po.txt",
        document_type="purchase_order",
        segments=[ExtractedSegment(text="Incoterm: FOB Nhava Sheva.", page_number=1)],
    )
    assert attempts["count"] == 2
    assert len(result.facts) == 1

    bad_json_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(200, json={
                "choices": [{"message": {"content": "not valid json {"}}]
            })
        )
    )
    bad_provider = NvidiaProvider(api_key="nvapi-test", max_retries=0, backoff_seconds=0.0, client=bad_json_client)
    with pytest.raises(AIProviderResponseError, match="not valid structured JSON"):
        bad_provider.extract_document(
            filename="po.txt",
            document_type="purchase_order",
            segments=[ExtractedSegment(text="Incoterm: FOB Nhava Sheva.")],
        )

    exhausted_client = httpx.Client(
        transport=httpx.MockTransport(
            lambda _req: httpx.Response(429, json={"error": {"message": "rate limit"}})
        )
    )
    exhausted_provider = NvidiaProvider(api_key="nvapi-test", max_retries=1, backoff_seconds=0.0, client=exhausted_client)
    with pytest.raises(AIProviderTransientError, match="429"):
        exhausted_provider.extract_document(
            filename="po.txt",
            document_type="purchase_order",
            segments=[ExtractedSegment(text="Incoterm: FOB Nhava Sheva.")],
        )


def test_digital_pdf_docx_xlsx_and_eml_extraction_in_deterministic_mode():
    client = TestClient(main.app)

    pdf_bytes = _build_digital_pdf([
        "Buyer: Al Noor Trading LLC. Quantity: 5,200 pieces in one lot.",
        "Packaging must use export-grade cartons.",
    ])
    ship_pdf, doc_pdf = _create_shipment_and_upload(client, "po.pdf", pdf_bytes, "application/pdf")
    res_pdf = client.post(f"/api/v1/shipments/{ship_pdf}/documents/{doc_pdf}/extract")
    assert res_pdf.status_code == 200
    obls_pdf = res_pdf.json()["candidate_obligations"]
    assert len(obls_pdf) == 2
    assert obls_pdf[0]["source"]["page_number"] == 1
    assert obls_pdf[1]["source"]["page_number"] == 2
    assert obls_pdf[0]["confirmation_status"] == "proposed"

    docx_bytes = _build_docx_bytes(
        ["Buyer requires Certificate of Origin prior to loading."],
        [["Incoterm", "FOB"], ["Penalty", "Penalty: 1% per day for late delivery."]],
    )
    ship_docx, doc_docx = _create_shipment_and_upload(
        client,
        "spec.docx",
        docx_bytes,
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
    res_docx = client.post(f"/api/v1/shipments/{ship_docx}/documents/{doc_docx}/extract")
    assert res_docx.status_code == 200
    assert any("Certificate of Origin" in item["requirement"] for item in res_docx.json()["candidate_obligations"])
    assert any("Penalty: 1% per day" in item["requirement"] for item in res_docx.json()["candidate_obligations"])

    xlsx_bytes = _build_xlsx_bytes({
        "PO": [
            ["Field", "Requirement"],
            ["Packing", "Packaging must use export-grade cartons."],
        ]
    })
    ship_xlsx, doc_xlsx = _create_shipment_and_upload(
        client,
        "order.xlsx",
        xlsx_bytes,
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    res_xlsx = client.post(f"/api/v1/shipments/{ship_xlsx}/documents/{doc_xlsx}/extract")
    assert res_xlsx.status_code == 200
    xlsx_obl = res_xlsx.json()["candidate_obligations"][0]
    assert xlsx_obl["source"]["cell_reference"] == "PO!B2"

    eml_bytes = (
        b"Subject: PO Revision\r\n"
        b"From: buyer@example.invalid\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Latest shipment date is 2026-12-28."
    )
    ship_eml, doc_eml = _create_shipment_and_upload(client, "email.eml", eml_bytes, "message/rfc822", "buyer_email")
    res_eml = client.post(f"/api/v1/shipments/{ship_eml}/documents/{doc_eml}/extract")
    assert res_eml.status_code == 200
    assert res_eml.json()["candidate_obligations"][0]["obligation_type"] == "timing"


def test_scanned_pdf_uses_nemotron_parse_and_requires_ai_when_disabled(monkeypatch):
    client = TestClient(main.app)
    scanned_bytes = _build_scanned_pdf()

    # Without AI provider, scanned PDF cannot be OCR'd and infers no facts.
    monkeypatch.setattr(main, "ai_provider", None)
    ship_no_ai, doc_no_ai = _create_shipment_and_upload(client, "scan.pdf", scanned_bytes, "application/pdf")
    res_no_ai = client.post(f"/api/v1/shipments/{ship_no_ai}/documents/{doc_no_ai}/extract")
    assert res_no_ai.status_code == 200
    assert res_no_ai.json()["status"] == "unsupported_format"
    assert "AI_PROVIDER=nvidia" in res_no_ai.json()["warnings"][0]

    # With AI provider, page image is sent to parse_page_image and verified deterministically.
    class FakeScannedProvider:
        def parse_page_image(self, image_bytes: bytes, mime_type: str = "image/png", *, page_number: int = 1) -> str:
            assert image_bytes.startswith(b"\x89PNG")
            assert page_number == 1
            return "Buyer: Al Noor LLC\nIncoterm: CIF Jebel Ali\nCertificate of Origin required."

        def extract_document(self, *, filename: str, document_type: str, segments: list[ExtractedSegment]) -> StructuredExtractionPayload:
            assert segments[0].scanned is True
            return StructuredExtractionPayload(
                facts=[
                    StructuredFactProposal(
                        field_name="incoterm",
                        proposed_value="CIF Jebel Ali",
                        confidence=0.9,
                        quoted_text="Incoterm: CIF Jebel Ali",
                        page_number=1,
                    ),
                ],
                obligations=[
                    StructuredObligationProposal(
                        obligation_type="documentary",
                        requirement="Certificate of Origin required.",
                        severity="block",
                        evidence_required=["certificate"],
                        quoted_text="Certificate of Origin required.",
                        page_number=1,
                    ),
                ],
            )

    monkeypatch.setattr(main, "ai_provider", FakeScannedProvider())
    ship_ai, doc_ai = _create_shipment_and_upload(client, "scan.pdf", scanned_bytes, "application/pdf")
    res_ai = client.post(f"/api/v1/shipments/{ship_ai}/documents/{doc_ai}/extract")
    assert res_ai.status_code == 200
    payload = res_ai.json()
    assert payload["status"] == "needs_review"
    assert payload["facts"][0]["source"]["page_number"] == 1
    assert payload["facts"][0]["source"]["start_character"] is not None
    assert payload["candidate_obligations"][0]["confirmation_status"] == "proposed"


def test_missing_and_ambiguous_quotations_are_rejected_and_idempotency_is_preserved(tmp_path, monkeypatch):
    repository, engine, storage = repository_for_test(tmp_path)
    monkeypatch.setattr(main, "repository", repository)
    calls = {"extract": 0}

    class FakeStrictProvider:
        def parse_page_image(self, image_bytes: bytes, mime_type: str = "image/png", *, page_number: int = 1) -> str:
            return ""

        def extract_document(self, *, filename: str, document_type: str, segments: list[ExtractedSegment]) -> StructuredExtractionPayload:
            calls["extract"] += 1
            return StructuredExtractionPayload(
                facts=[
                    StructuredFactProposal(
                        field_name="buyer_name",
                        proposed_value="Al Noor Trading LLC",
                        confidence=0.98,
                        quoted_text="Buyer: Al Noor Trading LLC",
                    ),
                    StructuredFactProposal(
                        field_name="hs_code_candidate",
                        proposed_value="610910",
                        confidence=0.8,
                        quoted_text="HS Code: 610910",  # Absent from source!
                    ),
                    StructuredFactProposal(
                        field_name="quantity",
                        proposed_value="5000",
                        confidence=0.85,
                        quoted_text="5000 pcs",  # Repeated twice -> ambiguous!
                    ),
                ],
                obligations=[
                    StructuredObligationProposal(
                        obligation_type="packaging",
                        requirement="Export cartons required",
                        severity="block",
                        evidence_required=["packing_list"],
                        quoted_text="Use export cartons.",
                    ),
                ],
            )

    monkeypatch.setattr(main, "ai_provider", FakeStrictProvider())
    client = TestClient(main.app)

    doc_text = b"Buyer: Al Noor Trading LLC\nLine A: 5000 pcs\nLine B: 5000 pcs\nUse export cartons."
    ship_id, doc_id = _create_shipment_and_upload(client, "po.txt", doc_text, "text/plain")

    first = client.post(f"/api/v1/shipments/{ship_id}/documents/{doc_id}/extract")
    assert first.status_code == 200
    body = first.json()
    assert len(body["facts"]) == 1
    assert body["facts"][0]["field_name"] == "buyer_name"
    assert body["facts"][0]["source"]["start_character"] == 0
    assert len(body["candidate_obligations"]) == 1
    assert body["candidate_obligations"][0]["confirmation_status"] == "proposed"
    assert len(body["warnings"]) == 2
    assert any("hs_code_candidate" in w for w in body["warnings"])
    assert any("quantity" in w for w in body["warnings"])
    assert storage.objects  # original bytes stored

    # Re-running extraction is idempotent and does not call AI or duplicate records.
    second = client.post(f"/api/v1/shipments/{ship_id}/documents/{doc_id}/extract")
    assert second.status_code == 200
    assert calls["extract"] == 1
    assert [item["id"] for item in second.json()["facts"]] == [item["id"] for item in body["facts"]]
    assert [item["id"] for item in second.json()["candidate_obligations"]] == [
        item["id"] for item in body["candidate_obligations"]
    ]
    workspace = client.get(f"/api/v1/shipments/{ship_id}/workspace").json()
    assert len(workspace["extracted_facts"]) == 1
    assert workspace["documents"][0]["source_reference_count"] == 2
    engine.dispose()


def test_ai_provider_failure_falls_back_and_corrupt_files_mark_document_failed(monkeypatch):
    client = TestClient(main.app)

    class FailingProvider:
        def parse_page_image(self, image_bytes: bytes, mime_type: str = "image/png", *, page_number: int = 1) -> str:
            raise AIProviderTransientError("timeout")

        def extract_document(self, *, filename: str, document_type: str, segments: list[ExtractedSegment]) -> StructuredExtractionPayload:
            raise AIProviderResponseError("NVIDIA returned invalid JSON")

    monkeypatch.setattr(main, "ai_provider", FailingProvider())
    ship_id, doc_id = _create_shipment_and_upload(client, "po.txt", b"Buyer: Test Co", "text/plain")
    failed = client.post(f"/api/v1/shipments/{ship_id}/documents/{doc_id}/extract")
    assert failed.status_code == 200
    assert any(
        "deterministic clause" in warning for warning in failed.json()["warnings"]
    )
    workspace = client.get(f"/api/v1/shipments/{ship_id}/workspace").json()
    assert workspace["documents"][0]["processing_status"] in {
        "extracted",
        "needs_review",
    }

    monkeypatch.setattr(main, "ai_provider", None)
    ship_bad, doc_bad = _create_shipment_and_upload(client, "bad.pdf", b"not a pdf", "application/pdf")
    corrupt = client.post(f"/api/v1/shipments/{ship_bad}/documents/{doc_bad}/extract")
    assert corrupt.status_code == 422
    assert corrupt.json()["detail"]["error"] == "extraction_failed"

    empty_upload = client.post(
        f"/api/v1/shipments/{ship_bad}/documents",
        data={"document_type": "purchase_order"},
        files={"file": ("empty.txt", b"", "text/plain")},
    )
    assert empty_upload.status_code == 422
    assert empty_upload.json()["detail"]["error"] == "empty_file"


def test_structured_extraction_covers_all_required_fields_and_persists_across_restart(tmp_path, monkeypatch):
    database_file = tmp_path / "restart.db"
    repository, engine, storage = repository_for_test(tmp_path)
    # Re-use a deterministic file-backed sqlite DB path so we can verify persistence after reload.
    from sqlalchemy import create_engine
    engine.dispose()
    persistent_engine = create_engine(f"sqlite:///{database_file}")
    metadata.create_all(persistent_engine)
    repo1 = PostgresRepository("postgresql+psycopg://test:test@localhost/exportsarthi", storage, engine=persistent_engine)
    monkeypatch.setattr(main, "repository", repo1)

    sample_po_text = (
        "Buyer: Al Noor Trading LLC\n"
        "Seller: Void Exports Pvt Ltd\n"
        "Product: 100% Cotton T-Shirts (HS 610910)\n"
        "Quantity: 5,200 pieces | Value: USD 26,000.00\n"
        "Destination: UAE | Incoterm: FOB Nhava Sheva\n"
        "Latest Shipment Date: 2026-12-28 | Delivery Date: 2027-01-12\n"
        "Payment Terms: 30 days from Bill of Lading\n"
        "Packing: Export-grade 5-ply cartons. Marking: Buyer PO#991 on all cartons. No partial shipment.\n"
        "Certificates: Certificate of Origin and SGS Pre-Shipment Inspection required.\n"
        "Penalty: 0.5% per day of contract value for late shipment.\n"
        "Amendment: Supersedes PO-2026-00 delivery schedule."
    )

    class FullCoverageProvider:
        def parse_page_image(self, image_bytes: bytes, mime_type: str = "image/png", *, page_number: int = 1) -> str:
            return ""

        def extract_document(self, *, filename: str, document_type: str, segments: list[ExtractedSegment]) -> StructuredExtractionPayload:
            return StructuredExtractionPayload(
                facts=[
                    StructuredFactProposal(field_name="buyer_name", proposed_value="Al Noor Trading LLC", quoted_text="Buyer: Al Noor Trading LLC", page_number=1),
                    StructuredFactProposal(field_name="seller_name", proposed_value="Void Exports Pvt Ltd", quoted_text="Seller: Void Exports Pvt Ltd", page_number=1),
                    StructuredFactProposal(field_name="product_description", proposed_value="100% Cotton T-Shirts", quoted_text="Product: 100% Cotton T-Shirts (HS 610910)", page_number=1),
                    StructuredFactProposal(field_name="hs_code_candidate", proposed_value="610910", quoted_text="(HS 610910)", page_number=1),
                    StructuredFactProposal(field_name="quantity", proposed_value="5200", quoted_text="Quantity: 5,200 pieces", page_number=1),
                    StructuredFactProposal(field_name="contract_value", proposed_value="26000.00", quoted_text="Value: USD 26,000.00", page_number=1),
                    StructuredFactProposal(field_name="destination_country", proposed_value="UAE", quoted_text="Destination: UAE", page_number=1),
                    StructuredFactProposal(field_name="incoterm", proposed_value="FOB Nhava Sheva", quoted_text="Incoterm: FOB Nhava Sheva", page_number=1),
                    StructuredFactProposal(field_name="latest_shipment_date", proposed_value="2026-12-28", quoted_text="Latest Shipment Date: 2026-12-28", page_number=1),
                    StructuredFactProposal(field_name="expected_delivery_date", proposed_value="2027-01-12", quoted_text="Delivery Date: 2027-01-12", page_number=1),
                    StructuredFactProposal(field_name="payment_terms", proposed_value="30 days from Bill of Lading", quoted_text="Payment Terms: 30 days from Bill of Lading", page_number=1),
                    StructuredFactProposal(field_name="packing_condition", proposed_value="Export-grade 5-ply cartons", quoted_text="Packing: Export-grade 5-ply cartons.", page_number=1),
                    StructuredFactProposal(field_name="marking_condition", proposed_value="Buyer PO#991 on all cartons", quoted_text="Marking: Buyer PO#991 on all cartons.", page_number=1),
                    StructuredFactProposal(field_name="shipment_condition", proposed_value="No partial shipment", quoted_text="No partial shipment.", page_number=1),
                    StructuredFactProposal(field_name="required_certificate", proposed_value="Certificate of Origin", quoted_text="Certificate of Origin", page_number=1),
                    StructuredFactProposal(field_name="required_inspection", proposed_value="SGS Pre-Shipment Inspection", quoted_text="SGS Pre-Shipment Inspection required.", page_number=1),
                    StructuredFactProposal(field_name="buyer_penalty", proposed_value="0.5% per day", quoted_text="Penalty: 0.5% per day of contract value for late shipment.", page_number=1),
                    StructuredFactProposal(field_name="amendment_instruction", proposed_value="Supersedes PO-2026-00 delivery schedule", quoted_text="Amendment: Supersedes PO-2026-00 delivery schedule.", page_number=1),
                ],
                obligations=[
                    StructuredObligationProposal(
                        obligation_type="documentary",
                        requirement="Certificate of Origin and SGS Pre-Shipment Inspection required.",
                        severity="block",
                        evidence_required=["certificate", "inspection_report"],
                        quoted_text="Certificates: Certificate of Origin and SGS Pre-Shipment Inspection required.",
                        page_number=1,
                    ),
                    StructuredObligationProposal(
                        obligation_type="amendment",
                        requirement="Supersedes PO-2026-00 delivery schedule.",
                        severity="warning",
                        evidence_required=["purchase_order"],
                        quoted_text="Amendment: Supersedes PO-2026-00 delivery schedule.",
                        page_number=1,
                        is_amendment=True,
                    ),
                ],
            )

    monkeypatch.setattr(main, "ai_provider", FullCoverageProvider())
    client = TestClient(main.app)
    pdf_bytes = _build_digital_pdf([sample_po_text])
    ship_id, doc_id = _create_shipment_and_upload(client, "sample_po.pdf", pdf_bytes, "application/pdf")

    extracted = client.post(f"/api/v1/shipments/{ship_id}/documents/{doc_id}/extract")
    assert extracted.status_code == 200
    payload = extracted.json()
    assert len(payload["facts"]) == 18
    assert len(payload["candidate_obligations"]) == 2
    assert all(obl["confirmation_status"] == "proposed" for obl in payload["candidate_obligations"])

    # Simulate process restart with a fresh PostgresRepository pointing to the same DB + storage.
    persistent_engine.dispose()
    restarted_engine = create_engine(f"sqlite:///{database_file}")
    repo2 = PostgresRepository("postgresql+psycopg://test:test@localhost/exportsarthi", storage, engine=restarted_engine)
    monkeypatch.setattr(main, "repository", repo2)

    workspace = client.get(f"/api/v1/shipments/{ship_id}/workspace").json()
    assert len(workspace["extracted_facts"]) == 18
    assert len(workspace["obligations"]) == 2
    assert len(workspace["amendments"]) == 1
    assert workspace["documents"][0]["source_reference_count"] == 20
    restarted_engine.dispose()
