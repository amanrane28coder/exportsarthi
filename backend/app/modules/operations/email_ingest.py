"""Automatic supplier/buyer email -> pending operational event extraction.

Deterministic, evidence-verified: every extracted event carries the verbatim
sentence it came from. No AI key required; Phase 1 NVIDIA extraction remains
available for documents, this parser is the always-on fallback that never
invents a date or delay. Ambiguous/absent signals raise OperationsError
(NEEDS_REVIEW) instead of guessing.
"""
import re
from datetime import date, datetime, timezone
from email import policy
from email.parser import BytesParser
from email.utils import parsedate_to_datetime

from .engine import OperationsError
from .models import OperationalEventCreate, OperationalRecord

TYPE_KEYWORDS = {
    "procurement": ["procurement", "fabric", "yarn", "raw material", "purchase order", "supplier dispatch", "material dispatch"],
    "production": ["production", "sewing", "stitching", "manufacturing", "cutting"],
    "inspection": ["inspection", "quality check", "qc "],
    "certificate": ["certificate", "certification", "test report"],
    "packing": ["packing", "carton"],
    "transport": ["transport", "truck", "pickup", "dispatch to port"],
    "vessel": ["vessel", "sailing", "etd"],
    "cutoff": ["cut-off", "cutoff", "gate-in", "gate in"],
    "port_milestone": ["port", "terminal", "berth"],
    "supplier": ["supplier"],
    "material": ["material"],
}
DELAY_PATTERNS = [
    r"delay(?:ed|s)?\s+(?:by\s+)?(\d+)\s*(?:calendar\s+)?days?",
    r"(\d+)\s*days?\s+(?:delay|late|later)",
    r"postponed\s+(?:by\s+)?(\d+)\s*days?",
    r"pushed\s+(?:back\s+)?(?:by\s+)?(\d+)\s*days?",
    r"shift(?:ed)?\s+(?:by\s+)?(\d+)\s*days?",
]
MONTHS = {m: i + 1 for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july",
     "august", "september", "october", "november", "december"])}
MONTHS.update({m[:3]: n for m, n in list(MONTHS.items())})


def parse_email(content: bytes, filename: str = "") -> dict:
    """Return sender/subject/date/body from .eml bytes or plain .txt."""
    text = content.decode("utf-8", errors="replace")
    sender = subject = ""
    source_ts = None
    body = text
    looks_eml = filename.lower().endswith(".eml") or re.search(
        r"^(From|Subject|Date):", text, re.M)
    if looks_eml:
        msg = BytesParser(policy=policy.default).parsebytes(content)
        sender = str(msg.get("From", "")).strip()
        subject = str(msg.get("Subject", "")).strip()
        raw_date = str(msg.get("Date", "")).strip()
        if raw_date:
            try:
                source_ts = parsedate_to_datetime(raw_date)
                if source_ts.tzinfo is None:
                    source_ts = source_ts.replace(tzinfo=timezone.utc)
            except (TypeError, ValueError):
                source_ts = None
        parts = []
        if msg.is_multipart():
            for part in msg.walk():
                if part.get_content_type() == "text/plain":
                    parts.append(part.get_content())
        elif msg.get_content_type() == "text/plain":
            parts.append(msg.get_content())
        body = "\n".join(parts) if parts else text
    return {"sender": sender, "subject": subject, "source_timestamp": source_ts, "body": body}


def _sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text).strip()
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", flat) if s.strip()]


def _extract_shift(body: str) -> tuple[int | None, str]:
    for sentence in _sentences(body):
        low = sentence.lower()
        for pattern in DELAY_PATTERNS:
            m = re.search(pattern, low)
            if m:
                return int(m.group(1)), sentence
    return None, ""


def _extract_new_date(body: str) -> tuple[date | None, str]:
    patterns = [
        (r"(\d{4})-(\d{2})-(\d{2})", "iso"),
        (r"(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})", "dmy"),
        (r"([A-Za-z]{3,9})\s+(\d{1,2}),?\s+(\d{4})", "mdy"),
    ]
    for sentence in _sentences(body):
        low = sentence.lower()
        if not any(k in low for k in ("revised", "rescheduled", "new date", "moved to",
                                       "now on", "dispatch on", "ready on", "delayed to")):
            continue
        for pattern, kind in patterns:
            m = re.search(pattern, sentence)
            if not m:
                continue
            try:
                if kind == "iso":
                    return date(int(m.group(1)), int(m.group(2)), int(m.group(3))), sentence
                if kind == "dmy" and m.group(2).lower() in MONTHS:
                    return date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))), sentence
                if kind == "mdy" and m.group(1).lower() in MONTHS:
                    return date(int(m.group(3)), MONTHS[m.group(1).lower()], int(m.group(2))), sentence
            except ValueError:
                continue
    return None, ""


def _match_record(body: str, subject: str, records: list[OperationalRecord]) -> OperationalRecord:
    haystack = f"{subject} {body}".lower()
    # Explicit external_id / record name mention wins.
    # Only distinctive multi-word names / hyphenated ids count as explicit
    # mentions; generic type words (supplier, production) go through scoring.
    named = [r for r in records
             if ("-" in r.external_id or "_" in r.external_id) and r.external_id.lower() in haystack
             or (" " in r.name and r.name.lower() in haystack)]
    if len(named) == 1:
        return named[0]
    if len(named) > 1:
        raise OperationsError("NEEDS_REVIEW: email mentions multiple operational records")
    scored = []
    for record in records:
        hits = sum(1 for kw in TYPE_KEYWORDS.get(record.record_type, []) if kw in haystack)
        if hits:
            scored.append((hits, record))
    if not scored:
        raise OperationsError("NEEDS_REVIEW: no operational record type recognised in email")
    scored.sort(key=lambda x: -x[0])
    top = [r for hits, r in scored if hits == scored[0][0]]
    # Prefer the most specific type when a generic supplier/material also hits.
    specific = [r for r in top if r.record_type not in ("supplier", "material")]
    candidates = specific or top
    if len(candidates) != 1:
        raise OperationsError(
            "NEEDS_REVIEW: email matches multiple records: "
            + ", ".join(r.external_id for r in candidates))
    return candidates[0]


def extract_event(content: bytes, filename: str, records: list[OperationalRecord],
                  planning_date: date | None = None, deadline: date | None = None) -> dict:
    """Extract a PENDING event payload + extraction metadata from an email file."""
    if not records:
        raise OperationsError("NEEDS_REVIEW: shipment has no operational records to update")
    parsed = parse_email(content, filename)
    body, subject = parsed["body"], parsed["subject"]
    record = _match_record(body, subject, records)
    shift, evidence = _extract_shift(body)
    new_date, date_evidence = _extract_new_date(body)
    new_values: dict = {}
    if shift is None and new_date is not None:
        base = record.planned_start or record.planned_finish
        if base is None:
            raise OperationsError("NEEDS_REVIEW: revised date found but record has no planned date")
        shift = (new_date - base).days
        evidence = date_evidence
        new_values = {"planned_start": new_date.isoformat()}
    if shift is None:
        raise OperationsError("NEEDS_REVIEW: no delay duration or revised date found in email")
    if evidence not in re.sub(r"\s+", " ", body):
        raise OperationsError("Evidence quote does not match email body")
    starts = [r.planned_start for r in records if r.planned_start]
    finishes = [r.due_date or r.planned_finish for r in records if r.due_date or r.planned_finish]
    payload = OperationalEventCreate(
        record_external_id=record.external_id,
        event_type=f"{record.record_type}_delay" if shift > 0 else f"{record.record_type}_update",
        shift_days=shift, new_values=new_values,
        source=f"email upload {filename or 'message'}"
               + (f" from {parsed['sender']}" if parsed["sender"] else ""),
        provenance="UNVERIFIABLE", evidence=evidence,
        source_timestamp=parsed["source_timestamp"],
        planning_date=planning_date or (min(starts) if starts else None),
        deadline=deadline or (max(finishes) if finishes else None),
    )
    return {"payload": payload, "sender": parsed["sender"], "subject": subject,
            "record_type": record.record_type, "extraction": "deterministic_email_parser",
            "needs_review": True}
