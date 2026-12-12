import io
from datetime import datetime, timezone
from uuid import uuid4

import docx
import openpyxl
from PIL import Image
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.models import Shipment, ShipmentCreate
from app.modules.vachan_amendments.repository import adapt_repository
from app.modules.vachan_amendments.router import create_vachan_router
from app.modules.vachan_amendments.service import VachanService


def build_digital_pdf(pages: list[str]) -> bytes:
    objects: list[bytes] = []

    def add_obj(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    font_id = add_obj(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    pages_id = add_obj(b"")
    page_ids: list[int] = []
    for text in pages:
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        commands = ["BT", "/F1 11 Tf", "50 740 Td"]
        for index, line in enumerate(escaped.splitlines() or [escaped]):
            if index:
                commands.append("0 -14 Td")
            commands.append(f"({line}) Tj")
        commands.append("ET")
        stream = "\n".join(commands).encode("latin-1")
        content_id = add_obj(
            f"<< /Length {len(stream)} >>\nstream\n".encode("ascii")
            + stream
            + b"\nendstream"
        )
        page_ids.append(
            add_obj(
                f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
                f"/Resources << /Font << /F1 {font_id} 0 R >> >> "
                f"/Contents {content_id} 0 R >>".encode("ascii")
            )
        )

    objects[pages_id - 1] = (
        f"<< /Type /Pages /Kids [{' '.join(f'{item} 0 R' for item in page_ids)}] "
        f"/Count {len(page_ids)} >>".encode("ascii")
    )
    catalog_id = add_obj(
        f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode("ascii")
    )
    output = io.BytesIO()
    output.write(b"%PDF-1.4\n")
    offsets = [0]
    for index, obj in enumerate(objects, start=1):
        offsets.append(output.tell())
        output.write(f"{index} 0 obj\n".encode("ascii"))
        output.write(obj)
        output.write(b"\nendobj\n")
    xref_offset = output.tell()
    output.write(
        f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode("ascii")
    )
    for offset in offsets[1:]:
        output.write(f"{offset:010d} 00000 n \n".encode("ascii"))
    output.write(
        f"trailer\n<< /Size {len(objects) + 1} /Root {catalog_id} 0 R >>\n"
        f"startxref\n{xref_offset}\n%%EOF\n".encode("ascii")
    )
    return output.getvalue()


def build_scanned_pdf() -> bytes:
    image = Image.new("RGB", (400, 200), "white")
    output = io.BytesIO()
    image.save(output, format="PDF")
    return output.getvalue()


def build_docx(paragraphs: list[str], table_rows: list[list[str]]) -> bytes:
    document = docx.Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    if table_rows:
        table = document.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for row_index, row in enumerate(table_rows):
            for column_index, value in enumerate(row):
                table.cell(row_index, column_index).text = value
    output = io.BytesIO()
    document.save(output)
    return output.getvalue()


def build_xlsx(sheets: dict[str, list[list[object]]]) -> bytes:
    workbook = openpyxl.Workbook()
    first_sheet = True
    for name, rows in sheets.items():
        sheet = workbook.active if first_sheet else workbook.create_sheet()
        sheet.title = name
        first_sheet = False
        for row in rows:
            sheet.append(row)
    output = io.BytesIO()
    workbook.save(output)
    return output.getvalue()


def make_shipment(repository) -> Shipment:
    now = datetime.now(timezone.utc)
    shipment = Shipment(
        **ShipmentCreate(
            buyer_name="Al Noor Trading LLC",
            product_description="Cotton T-shirts",
            destination_country="United Arab Emirates",
        ).model_dump(),
        id=uuid4(),
        created_at=now,
        updated_at=now,
    )
    return repository.create_shipment(shipment)


def build_test_client(repository, provider=None, *, max_upload_bytes=25 * 1024 * 1024):
    service = VachanService(
        adapt_repository(repository),
        ai_provider=provider,
        max_upload_bytes=max_upload_bytes,
    )
    app = FastAPI()
    app.include_router(create_vachan_router(lambda: service), prefix="/api/v1")
    return TestClient(app), service
