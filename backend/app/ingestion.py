import csv
import email
import email.policy
import html
import io
import re
from dataclasses import dataclass, field
from uuid import UUID

import docx
import openpyxl
from openpyxl.utils import get_column_letter
from pypdf import PdfReader
import pypdfium2 as pdfium

from app.ai.base import (
    AIProviderError,
    DocumentAIProvider,
    ExtractedSegment,
    StructuredFactProposal,
    StructuredObligationProposal,
)
from app.document_formats import UNSUPPORTED_EXTRACTION_WARNINGS
from app.models import Document, ExtractedFact, Obligation, SourceReference


class DocumentIngestionError(ValueError):
    """Raised when uploaded document bytes cannot be parsed for the declared MIME type."""


@dataclass
class IngestionOutput:
    segments: list[ExtractedSegment] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    unsupported: bool = False
    scanned_without_parser: bool = False

    @property
    def full_text(self) -> str:
        return "\n\n".join(segment.text for segment in self.segments if segment.text.strip())


_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MIN_EMBEDDED_PDF_CHARS = 20


def _decode_utf8(content: bytes, label: str) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentIngestionError(f"{label} is not valid UTF-8 text") from exc


def _ingest_txt(content: bytes) -> IngestionOutput:
    text = _decode_utf8(content, "Text document")
    if not text.strip():
        return IngestionOutput(warnings=["Uploaded text document contains no extractable text."])
    return IngestionOutput(
        segments=[ExtractedSegment(text=text, location_label="text")],
    )


def _ingest_csv(content: bytes) -> IngestionOutput:
    raw = _decode_utf8(content, "CSV document")
    reader = csv.reader(io.StringIO(raw))
    lines: list[str] = []
    cell_spans: dict[str, tuple[int, int]] = {}
    offset = 0

    for row_index, row in enumerate(reader, start=1):
        if not any(cell.strip() for cell in row):
            continue
        row_parts: list[str] = []
        row_prefix = f"Row {row_index} | "
        cursor = offset + len(row_prefix)
        for col_index, value in enumerate(row, start=1):
            cleaned = value.strip()
            if not cleaned:
                continue
            coord = f"{get_column_letter(col_index)}{row_index}"
            cell_entry = f"{coord}: {cleaned}"
            val_start = cursor + len(f"{coord}: ")
            val_end = val_start + len(cleaned)
            cell_spans[coord] = (val_start, val_end)
            row_parts.append(cell_entry)
            cursor += len(cell_entry) + 3
        if row_parts:
            line = row_prefix + " | ".join(row_parts)
            lines.append(line)
            offset += len(line) + 1

    if not lines:
        return IngestionOutput(warnings=["Uploaded CSV contains no non-empty cells."])
    return IngestionOutput(
        segments=[
            ExtractedSegment(
                text="\n".join(lines),
                location_label="csv",
                cell_spans=cell_spans,
            )
        ]
    )


def _strip_html(raw_html: str) -> str:
    no_scripts = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", raw_html, flags=re.IGNORECASE | re.DOTALL)
    plain = _HTML_TAG_RE.sub(" ", no_scripts)
    return re.sub(r"\s+", " ", html.unescape(plain)).strip()


def _ingest_eml(content: bytes) -> IngestionOutput:
    raw_text = _decode_utf8(content, "Email document")
    message = email.parser.BytesParser(policy=email.policy.default).parsebytes(content)
    header_lines = []
    for header in ("Subject", "From", "To", "Date"):
        val = message.get(header)
        if isinstance(val, str) and val.strip():
            header_lines.append(f"{header}: {val.strip()}")

    body_text = ""
    if message.is_multipart():
        plain_parts: list[str] = []
        html_parts: list[str] = []
        for part in message.walk():
            if part.get_content_maintype() == "multipart":
                continue
            if part.get_content_disposition() == "attachment":
                continue
            ctype = part.get_content_type()
            try:
                part_content = part.get_content()
            except Exception:
                payload = part.get_payload(decode=True) or b""
                part_content = payload.decode("utf-8", errors="replace")
            if not isinstance(part_content, str):
                continue
            if ctype == "text/plain" and part_content.strip():
                plain_parts.append(part_content.strip())
            elif ctype == "text/html" and part_content.strip():
                html_parts.append(_strip_html(part_content))
        body_text = "\n\n".join(plain_parts) if plain_parts else "\n\n".join(html_parts)
    else:
        if header_lines:
            try:
                payload = message.get_content()
            except Exception:
                payload = raw_text
            if isinstance(payload, str):
                body_text = _strip_html(payload) if message.get_content_type() == "text/html" else payload.strip()
        else:
            # Preserve headerless plain-text .eml fixtures verbatim for exact span resolution.
            body_text = raw_text

    combined = "\n".join(header_lines) + ("\n\n" + body_text if header_lines and body_text else body_text)
    if not combined.strip():
        return IngestionOutput(warnings=["Uploaded email contains no extractable text."])
    return IngestionOutput(
        segments=[ExtractedSegment(text=combined, location_label="email")]
    )


def _ingest_docx(content: bytes) -> IngestionOutput:
    try:
        document = docx.Document(io.BytesIO(content))
    except Exception as exc:
        raise DocumentIngestionError("Uploaded DOCX could not be parsed") from exc

    lines: list[str] = []
    for para in document.paragraphs:
        if para.text.strip():
            lines.append(para.text.strip())
    for table_index, table in enumerate(document.tables, start=1):
        for row_index, row in enumerate(table.rows, start=1):
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                lines.append(f"Table {table_index} Row {row_index}: " + " | ".join(cells))

    if not lines:
        return IngestionOutput(warnings=["Uploaded DOCX contains no extractable paragraphs or table cells."])
    return IngestionOutput(
        segments=[ExtractedSegment(text="\n".join(lines), location_label="docx")]
    )


def _ingest_xlsx(content: bytes) -> IngestionOutput:
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(content), data_only=True, read_only=True)
    except Exception as exc:
        raise DocumentIngestionError("Uploaded XLSX workbook could not be parsed") from exc

    segments: list[ExtractedSegment] = []
    try:
        for sheet_name in workbook.sheetnames:
            sheet = workbook[sheet_name]
            lines: list[str] = []
            cell_spans: dict[str, tuple[int, int]] = {}
            offset = 0
            for row_index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                for col_index, value in enumerate(row, start=1):
                    if value is None:
                        continue
                    text_val = str(value).strip()
                    if not text_val:
                        continue
                    coord = f"{sheet_name}!{get_column_letter(col_index)}{row_index}"
                    line = f"{coord}: {text_val}"
                    val_start = offset + len(f"{coord}: ")
                    val_end = val_start + len(text_val)
                    cell_spans[coord] = (val_start, val_end)
                    lines.append(line)
                    offset += len(line) + 1
            if lines:
                segments.append(
                    ExtractedSegment(
                        text="\n".join(lines),
                        location_label=sheet_name,
                        cell_spans=cell_spans,
                    )
                )
    finally:
        workbook.close()

    if not segments:
        return IngestionOutput(warnings=["Uploaded XLSX workbook contains no non-empty cells."])
    return IngestionOutput(segments=segments)


def _render_pdf_page_png(content: bytes, page_index: int) -> bytes:
    pdf_doc = pdfium.PdfDocument(content)
    try:
        page = pdf_doc[page_index]
        try:
            bitmap = page.render(scale=2.0)
            pil_image = bitmap.to_pil()
            buffer = io.BytesIO()
            pil_image.save(buffer, format="PNG")
            return buffer.getvalue()
        finally:
            page.close()
    finally:
        pdf_doc.close()


def _ingest_pdf(
    content: bytes,
    *,
    ai_provider: DocumentAIProvider | None,
    max_pages: int,
) -> IngestionOutput:
    try:
        reader = PdfReader(io.BytesIO(content))
        total_pages = len(reader.pages)
    except Exception as exc:
        raise DocumentIngestionError("Uploaded PDF could not be parsed") from exc

    if total_pages == 0:
        raise DocumentIngestionError("Uploaded PDF has no pages")

    warnings: list[str] = []
    if total_pages > max_pages:
        warnings.append(
            f"PDF has {total_pages} pages; processing was bounded to the first {max_pages} pages."
        )

    segments: list[ExtractedSegment] = []
    scanned_without_parser = False

    for page_index in range(min(total_pages, max_pages)):
        page_number = page_index + 1
        embedded = (reader.pages[page_index].extract_text() or "").strip()
        if len(embedded) >= _MIN_EMBEDDED_PDF_CHARS:
            segments.append(
                ExtractedSegment(
                    text=embedded,
                    page_number=page_number,
                    location_label=f"Page {page_number}",
                    scanned=False,
                )
            )
            continue

        if ai_provider is None:
            scanned_without_parser = True
            warnings.append(
                f"Page {page_number} has no embedded text (scanned image); AI_PROVIDER=nvidia is required to OCR scanned PDF pages."
            )
            continue

        try:
            png_bytes = _render_pdf_page_png(content, page_index)
        except Exception as exc:
            raise DocumentIngestionError(
                f"Failed to render scanned PDF page {page_number} to image"
            ) from exc

        parsed_text = ai_provider.parse_page_image(
            png_bytes,
            "image/png",
            page_number=page_number,
        ).strip()
        if parsed_text:
            segments.append(
                ExtractedSegment(
                    text=parsed_text,
                    page_number=page_number,
                    location_label=f"Page {page_number} (OCR)",
                    scanned=True,
                )
            )
        else:
            warnings.append(f"Scanned PDF page {page_number} yielded no text after OCR.")

    return IngestionOutput(
        segments=segments,
        warnings=warnings,
        scanned_without_parser=scanned_without_parser,
    )


def ingest_document_content(
    document: Document,
    content: bytes,
    *,
    ai_provider: DocumentAIProvider | None = None,
    max_pdf_pages: int = 20,
) -> IngestionOutput:
    """Parse uploaded document bytes into source-located text segments."""
    mime = document.mime_type or ""
    unsupported_warning = UNSUPPORTED_EXTRACTION_WARNINGS.get(mime)
    if unsupported_warning:
        return IngestionOutput(warnings=[unsupported_warning], unsupported=True)

    if mime == "text/plain":
        return _ingest_txt(content)
    if mime == "text/csv":
        return _ingest_csv(content)
    if mime == "message/rfc822":
        return _ingest_eml(content)
    if mime == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return _ingest_docx(content)
    if mime == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet":
        return _ingest_xlsx(content)
    if mime == "application/pdf":
        return _ingest_pdf(content, ai_provider=ai_provider, max_pages=max_pdf_pages)

    return IngestionOutput(
        warnings=[f"Extraction is not configured for MIME type '{mime or 'unknown'}'."],
        unsupported=True,
    )


def _find_matches(text: str, quote: str) -> list[tuple[int, int]]:
    matches: list[tuple[int, int]] = []
    cursor = 0
    while True:
        idx = text.find(quote, cursor)
        if idx < 0:
            break
        matches.append((idx, idx + len(quote)))
        cursor = idx + 1
    if matches:
        return matches

    tokens = quote.split()
    if not tokens:
        return []
    pattern = r"\s+".join(re.escape(token) for token in tokens)
    return [(m.start(), m.end()) for m in re.finditer(pattern, text)]


def _cell_for_span(
    cell_spans: dict[str, tuple[int, int]] | None,
    start: int,
    end: int,
) -> str | None:
    if not cell_spans:
        return None
    for coord, (c_start, c_end) in cell_spans.items():
        if start >= c_start and end <= c_end:
            return coord
        if max(start, c_start) < min(end, c_end):
            return coord
    return None


def resolve_quotation(
    document_id: UUID,
    segments: list[ExtractedSegment],
    quoted_text: str,
    *,
    page_number: int | None = None,
    cell_reference: str | None = None,
) -> SourceReference | None:
    """Deterministically resolve a quotation against extracted segments.

    Rejects absent or ambiguous quotations rather than trusting LLM offsets.
    """
    quote = quoted_text.strip()
    if not quote or not segments:
        return None

    candidate_segments = (
        [seg for seg in segments if seg.page_number == page_number]
        if page_number is not None
        else segments
    )
    if not candidate_segments:
        return None

    hits: list[tuple[ExtractedSegment, int, int, str | None]] = []
    for segment in candidate_segments:
        span_matches = _find_matches(segment.text, quote)
        if (
            len(span_matches) > 1
            and cell_reference
            and segment.cell_spans
            and cell_reference in segment.cell_spans
        ):
            c_start, c_end = segment.cell_spans[cell_reference]
            narrowed = [
                (s, e) for s, e in span_matches if max(s, c_start) < min(e, c_end)
            ]
            if narrowed:
                span_matches = narrowed
        for start, end in span_matches:
            resolved_cell = cell_reference or _cell_for_span(segment.cell_spans, start, end)
            hits.append((segment, start, end, resolved_cell))

    if len(hits) != 1:
        return None

    segment, start, end, resolved_cell = hits[0]
    return SourceReference(
        document_id=str(document_id),
        page_number=segment.page_number,
        start_character=start,
        end_character=end,
        quoted_text=segment.text[start:end],
        cell_reference=resolved_cell,
        location_label=segment.location_label,
    )


def verify_ai_proposals(
    document_id: UUID,
    segments: list[ExtractedSegment],
    fact_proposals: list[StructuredFactProposal],
    obligation_proposals: list[StructuredObligationProposal],
) -> tuple[list[ExtractedFact], list[Obligation], list[str], bool]:
    """Verify every AI proposal against extracted segments without trusting offsets."""
    verified_facts: list[ExtractedFact] = []
    verified_obligations: list[Obligation] = []
    warnings: list[str] = []
    has_amendment_signal = False
    seen_facts: set[tuple[str, str, str]] = set()
    seen_obligations: set[tuple[str, str, str]] = set()

    for proposal in fact_proposals:
        source = resolve_quotation(
            document_id,
            segments,
            proposal.quoted_text,
            page_number=proposal.page_number,
            cell_reference=proposal.cell_reference,
        )
        if source is None:
            warnings.append(
                f"Rejected ungrounded fact '{proposal.field_name}': quotation could not be uniquely verified in extracted text."
            )
            continue
        fact_key = (
            proposal.field_name,
            repr(proposal.proposed_value),
            source.quoted_text,
        )
        if fact_key in seen_facts:
            continue
        seen_facts.add(fact_key)
        verified_facts.append(
            ExtractedFact(
                field_name=proposal.field_name,
                proposed_value=proposal.proposed_value,
                normalized_value=proposal.normalized_value,
                confidence=proposal.confidence,
                verification_status="proposed",
                source=source,
            )
        )

    for proposal in obligation_proposals:
        source = resolve_quotation(
            document_id,
            segments,
            proposal.quoted_text,
            page_number=proposal.page_number,
            cell_reference=proposal.cell_reference,
        )
        if source is None:
            warnings.append(
                f"Rejected ungrounded obligation ({proposal.obligation_type}): quotation could not be uniquely verified in extracted text."
            )
            continue
        if proposal.is_amendment or proposal.obligation_type == "amendment":
            has_amendment_signal = True
        obl_key = (proposal.obligation_type, proposal.requirement, source.quoted_text)
        if obl_key in seen_obligations:
            continue
        seen_obligations.add(obl_key)
        verified_obligations.append(
            Obligation(
                obligation_type=proposal.obligation_type,
                requirement=proposal.requirement,
                applies_if={"context": "buyer_requirement"},
                satisfied_if={"evidence": "human_or_document_verification"},
                severity=proposal.severity,
                evidence_required=proposal.evidence_required
                or ["invoice", "packing_list", "shipping_evidence"],
                source=source,
                confirmation_status="proposed",
                fulfilment_status="unverifiable",
            )
        )

    return verified_facts, verified_obligations, warnings, has_amendment_signal


def extract_verified_content(
    document: Document,
    content: bytes,
    *,
    ai_provider: DocumentAIProvider | None = None,
    max_pdf_pages: int = 20,
) -> tuple[IngestionOutput, list[ExtractedFact], list[Obligation], bool]:
    """Run ingestion and AI/deterministic extraction with strict source verification."""
    from app.domain.vachan import propose_obligations_from_segments

    ingestion = ingest_document_content(
        document,
        content,
        ai_provider=ai_provider,
        max_pdf_pages=max_pdf_pages,
    )
    if ingestion.unsupported or not ingestion.segments:
        return ingestion, [], [], False

    if ai_provider is None:
        obligations = propose_obligations_from_segments(document.id, ingestion.segments)
        return ingestion, [], obligations, False

    try:
        payload = ai_provider.extract_document(
            filename=document.filename,
            document_type=document.document_type,
            segments=ingestion.segments,
        )
    except AIProviderError as exc:
        obligations = propose_obligations_from_segments(document.id, ingestion.segments)
        ingestion.warnings.append(
            f"AI extraction unavailable ({exc}); deterministic clause proposals only."
        )
        return ingestion, [], obligations, False

    facts, obligations, verification_warnings, has_amendment_signal = verify_ai_proposals(
        document.id,
        ingestion.segments,
        payload.facts,
        payload.obligations,
    )
    ingestion.warnings.extend(payload.warnings)
    ingestion.warnings.extend(verification_warnings)
    return ingestion, facts, obligations, has_amendment_signal
