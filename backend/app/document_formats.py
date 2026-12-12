UPLOAD_MIME_EXTENSIONS = {
    "text/plain": ".txt",
    "text/csv": ".csv",
    "message/rfc822": ".eml",
    "application/pdf": ".pdf",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
}

UNSUPPORTED_EXTRACTION_WARNINGS = {
    "text/csv": (
        "CSV table extraction with row and cell source references is not configured; "
        "the original CSV is retained and no facts were inferred."
    ),
    "application/pdf": (
        "PDF text/layout extraction, including OCR for scanned pages, is not configured; "
        "the original PDF is retained and no facts were inferred."
    ),
    "application/vnd.ms-excel": (
        "Legacy Excel workbook extraction with worksheet and cell source references is not "
        "configured; the original workbook is retained and no facts were inferred."
    ),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": (
        "Excel workbook extraction with worksheet and cell source references is not configured; "
        "the original workbook is retained and no facts were inferred."
    ),
}

UNSUPPORTED_UPLOAD_MESSAGE = (
    "Unsupported upload format. Original-file storage accepts TXT, CSV, EML, PDF, XLS, and XLSX; "
    "PDF and spreadsheet extraction is not configured."
)
