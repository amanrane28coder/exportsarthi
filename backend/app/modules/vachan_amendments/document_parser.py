import csv
import email.policy
import html
import io
import logging
import re
import zipfile
from datetime import datetime
from email.parser import BytesParser
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import PurePath
from typing import Protocol

import docx
import openpyxl
from openpyxl.utils import get_column_letter
from pypdf import PdfReader
import pypdfium2 as pdfium

from app.modules.vachan_amendments.schemas import DocumentParseResult, EmailMetadata, EvidenceSegment


logger = logging.getLogger(__name__)

PDF_MIME = "application/pdf"
DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_MIME = "text/csv"
TXT_MIME = "text/plain"
EML_MIME = "message/rfc822"

SUPPORTED_MIME_BY_SUFFIX = {
    ".pdf": PDF_MIME,
    ".docx": DOCX_MIME,
    ".xlsx": XLSX_MIME,
    ".csv": CSV_MIME,
    ".txt": TXT_MIME,
    ".eml": EML_MIME,
}

MIME_EXTENSIONS = {mime: suffix for suffix, mime in SUPPORTED_MIME_BY_SUFFIX.items()}
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 250 * 1024 * 1024


class DocumentValidationError(ValueError):
    pass


class UnsupportedDocumentFormat(DocumentValidationError):
    pass


class PageImageParser(Protocol):
    def parse_page_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        *,
        page_number: int = 1,
    ) -> str: ...


def safe_filename(filename: str) -> str:
    basename = PurePath(filename.replace("\\", "/")).name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", basename).strip(" .")
    if not cleaned or cleaned in {".", ".."}:
        raise DocumentValidationError("A valid filename is required")
    return cleaned[:255]


def _validate_archive(content: bytes, suffix: str) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
            total_size = sum(entry.file_size for entry in archive.infolist())
    except (OSError, zipfile.BadZipFile) as exc:
        raise DocumentValidationError("Office document is not a valid ZIP package") from exc

    if total_size > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
        raise DocumentValidationError("Office document expands beyond the supported size limit")
    required_entry = "word/document.xml" if suffix == ".docx" else "xl/workbook.xml"
    if "[Content_Types].xml" not in names or required_entry not in names:
        raise DocumentValidationError(f"File signature does not match {suffix} format")


def validate_document(
    filename: str,
    mime_type: str | None,
    content: bytes,
    *,
    max_bytes: int,
) -> tuple[str, str, bytes]:
    if not content:
        raise DocumentValidationError("Uploaded document is empty")
    if len(content) > max_bytes:
        raise DocumentValidationError(f"Document exceeds the {max_bytes}-byte upload limit")

    clean_name = safe_filename(filename)
    suffix = PurePath(clean_name).suffix.lower()
    expected_mime = SUPPORTED_MIME_BY_SUFFIX.get(suffix)
    if expected_mime is None:
        raise UnsupportedDocumentFormat(
            "Supported upload formats are PDF, DOCX, XLSX, CSV, TXT, and EML"
        )

    supplied_mime = (mime_type or "").split(";", 1)[0].strip().lower()
    if supplied_mime and supplied_mime != "application/octet-stream" and supplied_mime != expected_mime:
        raise DocumentValidationError(
            f"Content type '{supplied_mime}' does not match the {suffix} filename"
        )

    if suffix == ".pdf" and not content.startswith(b"%PDF-"):
        raise DocumentValidationError("PDF signature is missing or invalid")
    if suffix in {".docx", ".xlsx"}:
        _validate_archive(content, suffix)
    if suffix in {".txt", ".csv"}:
        if b"\x00" in content:
            raise DocumentValidationError("Text document contains binary data")
        try:
            content.decode("utf-8-sig")
        except UnicodeDecodeError as exc:
            raise DocumentValidationError("Text document must be UTF-8 encoded") from exc
    if suffix == ".eml":
        message = BytesParser(policy=email.policy.default).parsebytes(content)
        if not any(message.get(header) for header in ("From", "To", "Subject", "Date", "Message-ID")):
            raise DocumentValidationError("Email file does not contain recognizable message headers")

    return clean_name, expected_mime, content


def _text_segment(text: str, label: str, *, cell: str | None = None) -> EvidenceSegment:
    return EvidenceSegment(
        text=text,
        cell_reference=cell,
        location_label=label,
    )


def _parse_text(content: bytes) -> DocumentParseResult:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentValidationError("Text document must be UTF-8 encoded") from exc
    if not text.strip():
        return DocumentParseResult(warnings=["Text document contains no extractable text."])
    return DocumentParseResult(segments=[_text_segment(text, "Text document")])


def _parse_csv(content: bytes) -> DocumentParseResult:
    try:
        raw = content.decode("utf-8-sig")
        rows = csv.reader(io.StringIO(raw, newline=""))
        segments: list[EvidenceSegment] = []
        for row_number, row in enumerate(rows, start=1):
            for column_number, value in enumerate(row, start=1):
                if value.strip():
                    cell = f"{get_column_letter(column_number)}{row_number}"
                    segments.append(
                        _text_segment(value, f"CSV row {row_number}", cell=cell)
                    )
    except (UnicodeDecodeError, csv.Error) as exc:
        raise DocumentValidationError("CSV document could not be decoded") from exc
    if not segments:
        return DocumentParseResult(warnings=["CSV contains no non-empty cells."])
    return DocumentParseResult(segments=segments)


def _html_to_text(value: str) -> str:
    no_script = re.sub(
        r"<(script|style)[^>]*>.*?</\1>",
        " ",
        value,
        flags=re.IGNORECASE | re.DOTALL,
    )
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", no_script))).strip()


def _parse_eml(content: bytes) -> DocumentParseResult:
    message = BytesParser(policy=email.policy.default).parsebytes(content)
    metadata = EmailMetadata(
        sender=parseaddr(str(message.get("From", "")))[1] or None,
        received_at=_parse_email_date(message.get("Date")),
        message_id=str(message.get("Message-ID")) if message.get("Message-ID") else None,
        subject=str(message.get("Subject")) if message.get("Subject") else None,
        attachment_names=[
            str(part.get_filename())
            for part in message.walk()
            if part.get_content_disposition() == "attachment" and part.get_filename()
        ],
    )

    segments: list[EvidenceSegment] = []
    for header, value in (
        ("Subject", metadata.subject),
        ("From", str(message.get("From")) if message.get("From") else None),
        ("Date", str(message.get("Date")) if message.get("Date") else None),
    ):
        if value:
            segments.append(_text_segment(f"{header}: {value}", f"Email {header}"))

    parts = message.walk() if message.is_multipart() else [message]
    plain_text: list[str] = []
    html_text: list[str] = []
    for part in parts:
        if part.get_content_maintype() == "multipart" or part.get_content_disposition() == "attachment":
            continue
        content_type = part.get_content_type()
        if content_type not in {"text/plain", "text/html"}:
            continue
        try:
            payload = part.get_content()
        except (LookupError, UnicodeDecodeError):
            decoded = part.get_payload(decode=True) or b""
            payload = decoded.decode(part.get_content_charset() or "utf-8", errors="replace")
        if not isinstance(payload, str):
            continue
        if content_type == "text/plain" and payload.strip():
            plain_text.append(payload.strip())
        elif content_type == "text/html" and payload.strip():
            html_text.append(_html_to_text(payload))

    body = "\n\n".join(plain_text or html_text)
    if body.strip():
        segments.append(_text_segment(body, "Email body"))
    if not segments:
        return DocumentParseResult(
            warnings=["Email contains no extractable headers or body text."],
            email=metadata,
        )
    return DocumentParseResult(segments=segments, email=metadata)


def _parse_docx(content: bytes) -> DocumentParseResult:
    try:
        document = docx.Document(io.BytesIO(content))
    except Exception as exc:
        logger.exception("DOCX parser rejected a previously validated upload")
        raise DocumentValidationError("DOCX document could not be parsed") from exc

    segments: list[EvidenceSegment] = []
    for index, paragraph in enumerate(document.paragraphs, start=1):
        if paragraph.text.strip():
            segments.append(_text_segment(paragraph.text, f"DOCX paragraph {index}"))
    for table_index, table in enumerate(document.tables, start=1):
        for row_index, row in enumerate(table.rows, start=1):
            for column_index, cell in enumerate(row.cells, start=1):
                if cell.text.strip():
                    reference = f"Table{table_index}!R{row_index}C{column_index}"
                    segments.append(
                        _text_segment(
                            cell.text,
                            f"DOCX table {table_index}, row {row_index}",
                            cell=reference,
                        )
                    )
    if not segments:
        return DocumentParseResult(warnings=["DOCX contains no extractable paragraphs or table cells."])
    return DocumentParseResult(segments=segments)


def _parse_xlsx(content: bytes) -> DocumentParseResult:
    try:
        workbook = openpyxl.load_workbook(
            io.BytesIO(content),
            data_only=True,
            read_only=True,
        )
    except Exception as exc:
        logger.exception("XLSX parser rejected a previously validated upload")
        raise DocumentValidationError("XLSX workbook could not be parsed") from exc

    segments: list[EvidenceSegment] = []
    try:
        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            for row_number, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                for column_number, value in enumerate(row, start=1):
                    if value is None:
                        continue
                    text = str(value).strip()
                    if text:
                        cell = f"{sheet_name}!{get_column_letter(column_number)}{row_number}"
                        segments.append(
                            _text_segment(text, f"Worksheet {sheet_name}", cell=cell)
                        )
    finally:
        workbook.close()
    if not segments:
        return DocumentParseResult(warnings=["XLSX workbook contains no non-empty cells."])
    return DocumentParseResult(segments=segments)


def _render_pdf_page(content: bytes, page_index: int) -> bytes:
    document = pdfium.PdfDocument(content)
    try:
        page = document[page_index]
        try:
            bitmap = page.render(scale=2.0)
            image = bitmap.to_pil()
            output = io.BytesIO()
            image.save(output, format="PNG")
            return output.getvalue()
        finally:
            page.close()
    finally:
        document.close()


def _docling_segments(content: bytes) -> tuple[list[EvidenceSegment], str | None]:
    try:
        from docling.datamodel.base_models import DocumentStream
        from docling.document_converter import DocumentConverter
    except ImportError:
        return [], None

    try:
        stream = DocumentStream(name="document.pdf", stream=io.BytesIO(content))
        converted = DocumentConverter().convert(stream)
        items: list[EvidenceSegment] = []
        for item, _ in converted.document.iterate_items():
            value = getattr(item, "text", None)
            label = str(getattr(item, "label", "layout"))
            if label == "table":
                value = item.export_to_markdown()
            if not isinstance(value, str) or not value.strip():
                continue
            provenance = getattr(item, "prov", None) or []
            page_number = getattr(provenance[0], "page_no", None) if provenance else None
            items.append(
                EvidenceSegment(
                    text=value.strip(),
                    page_number=page_number if isinstance(page_number, int) and page_number > 0 else None,
                    location_label=f"Docling {label}",
                )
            )
        return items, None
    except Exception as exc:
        logger.exception("Docling failed to process a digital PDF; native PDF extraction will be used")
        return [], f"Docling layout/table extraction failed; native PDF text was used ({exc.__class__.__name__})."


def _parse_pdf(
    content: bytes,
    *,
    page_parser: PageImageParser | None,
    max_pages: int,
) -> DocumentParseResult:
    try:
        reader = PdfReader(io.BytesIO(content), strict=False)
        total_pages = len(reader.pages)
    except Exception as exc:
        logger.exception("PDF parser rejected a previously validated upload")
        raise DocumentValidationError("PDF document could not be parsed") from exc
    if total_pages < 1:
        raise DocumentValidationError("PDF document contains no pages")

    warnings: list[str] = []
    if total_pages > max_pages:
        warnings.append(f"PDF page processing was limited to the first {max_pages} of {total_pages} pages.")

    segments: list[EvidenceSegment] = []
    scanned_pages: list[int] = []
    for page_index in range(min(total_pages, max_pages)):
        page_number = page_index + 1
        try:
            text = (reader.pages[page_index].extract_text() or "").strip()
        except Exception as exc:
            logger.exception("Could not extract embedded text from PDF page %s", page_number)
            text = ""
            warnings.append(f"Embedded text extraction failed on PDF page {page_number}.")
        if text:
            segments.append(
                EvidenceSegment(
                    text=text,
                    page_number=page_number,
                    location_label=f"PDF page {page_number}",
                )
            )
        else:
            scanned_pages.append(page_number)

    if not scanned_pages:
        docling, docling_warning = _docling_segments(content)
        if docling:
            segments = docling
        if docling_warning:
            warnings.append(docling_warning)
    elif page_parser is None:
        warnings.extend(
            f"PDF page {page_number} is scanned and requires the configured NVIDIA Nemotron Parse provider."
            for page_number in scanned_pages
        )
    else:
        for page_number in scanned_pages:
            try:
                page_image = _render_pdf_page(content, page_number - 1)
                parsed_text = page_parser.parse_page_image(
                    page_image,
                    "image/png",
                    page_number=page_number,
                ).strip()
            except Exception:
                logger.exception("Scanned PDF OCR failed on page %s", page_number)
                raise
            if parsed_text:
                segments.append(
                    EvidenceSegment(
                        text=parsed_text,
                        page_number=page_number,
                        location_label=f"Scanned PDF page {page_number}",
                        scanned=True,
                    )
                )
            else:
                warnings.append(f"Scanned PDF page {page_number} yielded no text after OCR.")

    return DocumentParseResult(segments=segments, warnings=warnings)


def parse_document(
    mime_type: str,
    content: bytes,
    *,
    page_parser: PageImageParser | None = None,
    max_pdf_pages: int = 20,
) -> DocumentParseResult:
    if mime_type == TXT_MIME:
        return _parse_text(content)
    if mime_type == CSV_MIME:
        return _parse_csv(content)
    if mime_type == EML_MIME:
        return _parse_eml(content)
    if mime_type == DOCX_MIME:
        return _parse_docx(content)
    if mime_type == XLSX_MIME:
        return _parse_xlsx(content)
    if mime_type == PDF_MIME:
        return _parse_pdf(content, page_parser=page_parser, max_pages=max_pdf_pages)
    raise UnsupportedDocumentFormat(f"Extraction is not configured for MIME type '{mime_type or 'unknown'}'")


def _parse_email_date(value: object) -> datetime | None:
    if not value:
        return None
    try:
        return parsedate_to_datetime(str(value))
    except (TypeError, ValueError, OverflowError):
        return None
