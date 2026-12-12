UPLOAD_MIME_EXTENSIONS = {
    "text/plain": ".txt",
    "text/csv": ".csv",
    "message/rfc822": ".eml",
    "application/pdf": ".pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.ms-excel": ".xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
}

UNSUPPORTED_EXTRACTION_WARNINGS = {
    "application/vnd.ms-excel": (
        "Legacy Excel (.xls) extraction is not supported; upload .xlsx or CSV for extraction. "
        "The original .xls file is retained and no facts were inferred."
    ),
}

UNSUPPORTED_UPLOAD_MESSAGE = (
    "Unsupported upload format. Original-file storage accepts TXT, CSV, EML, PDF, DOCX, XLS, and XLSX."
)
