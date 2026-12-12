import csv
import io

import pytest

from app.modules.vachan_amendments.document_parser import (
    DOCX_MIME,
    EML_MIME,
    PDF_MIME,
    XLSX_MIME,
    DocumentValidationError,
    UnsupportedDocumentFormat,
    parse_document,
    validate_document,
)
from tests.modules.vachan_amendments.helpers import (
    build_digital_pdf,
    build_docx,
    build_scanned_pdf,
    build_xlsx,
)


def test_digital_pdf_is_segmented_by_page():
    content = build_digital_pdf(
        [
            "Buyer: Al Noor Trading LLC.",
            "Quantity: 500 cartons must ship by 2026-09-10.",
        ]
    )
    parsed = parse_document(PDF_MIME, content)

    assert [segment.page_number for segment in parsed.segments] == [1, 2]
    assert "Al Noor Trading LLC" in parsed.segments[0].text
    assert "500 cartons" in parsed.segments[1].text


def test_scanned_pdf_renders_pages_and_calls_nemotron_parse():
    content = build_scanned_pdf()

    class FakePageParser:
        calls = 0

        def parse_page_image(self, image_bytes, mime_type="image/png", *, page_number=1):
            self.calls += 1
            assert image_bytes.startswith(b"\x89PNG")
            assert mime_type == "image/png"
            assert page_number == 1
            return "Certificate of Origin is required."

    provider = FakePageParser()
    parsed = parse_document(PDF_MIME, content, page_parser=provider)

    assert provider.calls == 1
    assert parsed.segments[0].scanned is True
    assert parsed.segments[0].page_number == 1
    assert parsed.segments[0].text == "Certificate of Origin is required."


def test_docx_preserves_paragraph_and_table_cell_locations():
    content = build_docx(
        ["Buyer requires a Certificate of Origin."],
        [["Field", "Requirement"], ["Packing", "Use export-grade cartons."]],
    )
    parsed = parse_document(DOCX_MIME, content)

    assert parsed.segments[0].location_label == "DOCX paragraph 1"
    assert any(item.cell_reference == "Table1!R2C2" for item in parsed.segments)
    assert any(item.text == "Use export-grade cartons." for item in parsed.segments)


def test_xlsx_preserves_worksheet_cell_references():
    content = build_xlsx(
        {"PO": [["Field", "Requirement"], ["Packing", "Use export-grade cartons."]]}
    )
    parsed = parse_document(XLSX_MIME, content)

    requirement = next(item for item in parsed.segments if item.text.startswith("Use export"))
    assert requirement.cell_reference == "PO!B2"
    assert requirement.location_label == "Worksheet PO"


def test_csv_and_eml_capture_cell_and_message_metadata():
    csv_content = io.StringIO()
    writer = csv.writer(csv_content)
    writer.writerow(["Field", "Requirement"])
    writer.writerow(["Quantity", "500 cartons"])
    csv_result = parse_document("text/csv", csv_content.getvalue().encode("utf-8"))
    assert any(item.cell_reference == "B2" and item.text == "500 cartons" for item in csv_result.segments)

    email_content = (
        b"Subject: PO revision\r\n"
        b"From: Buyer <buyer@example.invalid>\r\n"
        b"Date: Wed, 10 Jun 2026 10:00:00 +0000\r\n"
        b"Message-ID: <revision-1@example.invalid>\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Latest shipment date is 2026-09-10."
    )
    email_result = parse_document(EML_MIME, email_content)
    assert email_result.email is not None
    assert email_result.email.sender == "buyer@example.invalid"
    assert email_result.email.message_id == "<revision-1@example.invalid>"
    assert any("Latest shipment date" in item.text for item in email_result.segments)


def test_eml_captures_attachment_names_for_reviewed_version_relationships():
    email_content = (
        b"Subject: PO revision\r\n"
        b"From: Buyer <buyer@example.invalid>\r\n"
        b"MIME-Version: 1.0\r\n"
        b'Content-Type: multipart/mixed; boundary="boundary-1"\r\n\r\n'
        b"--boundary-1\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Please review the attached revision.\r\n"
        b"--boundary-1\r\n"
        b"Content-Type: application/octet-stream\r\n"
        b'Content-Disposition: attachment; filename="po-revised.xlsx"\r\n'
        b"Content-Transfer-Encoding: base64\r\n\r\n"
        b"UEsDBA==\r\n"
        b"--boundary-1--\r\n"
    )

    parsed = parse_document(EML_MIME, email_content)

    assert parsed.email is not None
    assert parsed.email.attachment_names == ["po-revised.xlsx"]


def test_invalid_signature_mime_size_and_unsupported_extension_are_rejected():
    with pytest.raises(DocumentValidationError, match="signature"):
        validate_document("bad.pdf", PDF_MIME, b"not a pdf", max_bytes=1024)
    with pytest.raises(DocumentValidationError, match="does not match"):
        validate_document("order.pdf", DOCX_MIME, b"%PDF-1.4", max_bytes=1024)
    with pytest.raises(DocumentValidationError, match="upload limit"):
        validate_document("order.txt", "text/plain", b"x" * 10, max_bytes=5)
    with pytest.raises(UnsupportedDocumentFormat, match="Supported upload formats"):
        validate_document("order.xls", "application/vnd.ms-excel", b"legacy", max_bytes=1024)


def test_office_signature_requires_the_expected_package_parts():
    with pytest.raises(DocumentValidationError, match="not a valid ZIP"):
        validate_document("order.docx", DOCX_MIME, b"PK\x03\x04invalid", max_bytes=1024)
