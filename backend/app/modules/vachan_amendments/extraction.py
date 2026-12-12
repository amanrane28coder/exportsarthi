import json
import re
import time
from dataclasses import dataclass
from typing import Any, Protocol

import httpx
from pydantic import ValidationError

from app.modules.vachan_amendments.schemas import EvidenceSegment, StructuredExtraction


DEFAULT_LIGHTNING_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
DEFAULT_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_NVIDIA_PARSE_URL = (
    "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-parse/parse"
)
RETRYABLE_STATUS_CODES = {408, 429, 500, 502, 503, 504}
MAX_EXTRACTION_CHUNKS = 6


class AIProviderError(RuntimeError):
    pass


class AIProviderConfigurationError(AIProviderError):
    pass


class AIProviderTransientError(AIProviderError):
    pass


class AIProviderResponseError(AIProviderError):
    pass


class ExtractionProvider(Protocol):
    def parse_page_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        *,
        page_number: int = 1,
    ) -> str: ...

    def extract_document(
        self,
        *,
        filename: str,
        document_type: str,
        segments: list[EvidenceSegment],
    ) -> StructuredExtraction: ...


@dataclass(frozen=True)
class NvidiaConfig:
    api_key: str
    model: str = DEFAULT_LIGHTNING_MODEL
    base_url: str = DEFAULT_NVIDIA_BASE_URL
    parse_url: str = DEFAULT_NVIDIA_PARSE_URL
    timeout_seconds: float = 45.0
    max_retries: int = 2
    max_input_chars: int = 24000
    backoff_seconds: float = 0.75


_EXTRACTION_PROMPT = """You extract buyer, seller, product, quantity, amount, currency, destination, Incoterm, date, and buyer-obligation proposals from export documents.
Use only the supplied source segments. Do not invent facts, rules, dates, rates, penalties, or quotations.
Every fact and obligation must include an exact verbatim quoted_text copied from one segment and its page_number or cell_reference when present. Do not return offsets.
Return a JSON object with facts, obligations, and warnings arrays, matching the provided schema. All extracted obligations are proposals and require human review."""


def _strip_json_fence(value: str) -> str:
    cleaned = value.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _response_error(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return f"HTTP {response.status_code}"
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            return error["message"][:300]
        if isinstance(error, str):
            return error[:300]
        if isinstance(body.get("detail"), str):
            return body["detail"][:300]
        if isinstance(body.get("message"), str):
            return body["message"][:300]
    return f"HTTP {response.status_code}"


def _parse_text_from_response(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "\n".join(
            text for item in value if (text := _parse_text_from_response(item)).strip()
        )
    if isinstance(value, dict):
        for key in ("text", "markdown", "content"):
            item = value.get(key)
            if isinstance(item, str) and item.strip():
                return item
        for key in ("data", "bboxes", "pages", "results"):
            item = value.get(key)
            if item is not None:
                text = _parse_text_from_response(item)
                if text.strip():
                    return text
    return ""


def _segments_to_prompt(segments: list[EvidenceSegment]) -> str:
    return "\n\n".join(
        "\n".join(
            part
            for part in (
                f"[page {segment.page_number}]" if segment.page_number is not None else None,
                f"[cell {segment.cell_reference}]" if segment.cell_reference else None,
                f"[{segment.location_label}]" if segment.location_label else None,
                segment.text,
            )
            if part
        )
        for segment in segments
        if segment.text.strip()
    )


class NvidiaProvider:
    """NVIDIA Nemotron 3.5 Lightning and Parse adapter using server-side credentials."""

    def __init__(
        self,
        config: NvidiaConfig,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        if not config.api_key.strip():
            raise AIProviderConfigurationError(
                "AI_PROVIDER_API_KEY is required when AI_PROVIDER=nvidia"
            )
        self.config = NvidiaConfig(
            api_key=config.api_key.strip(),
            model=config.model.strip() or DEFAULT_LIGHTNING_MODEL,
            base_url=config.base_url.rstrip("/"),
            parse_url=config.parse_url.strip(),
            timeout_seconds=max(1.0, config.timeout_seconds),
            max_retries=max(0, config.max_retries),
            max_input_chars=max(1000, config.max_input_chars),
            backoff_seconds=max(0.0, config.backoff_seconds),
        )
        self._client = client

    def _send(
        self,
        method: str,
        url: str,
        *,
        json_payload: dict[str, Any] | None = None,
        files: dict[str, tuple[str, bytes, str]] | None = None,
    ) -> httpx.Response:
        last_error: Exception | None = None
        for attempt in range(self.config.max_retries + 1):
            try:
                if self._client is not None:
                    response = self._client.request(
                        method,
                        url,
                        headers={"Authorization": f"Bearer {self.config.api_key}", "Accept": "application/json"},
                        json=json_payload,
                        files=files,
                        timeout=self.config.timeout_seconds,
                    )
                else:
                    with httpx.Client(timeout=self.config.timeout_seconds) as client:
                        response = client.request(
                            method,
                            url,
                            headers={"Authorization": f"Bearer {self.config.api_key}", "Accept": "application/json"},
                            json=json_payload,
                            files=files,
                        )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.config.max_retries:
                    time.sleep(self.config.backoff_seconds * (2**attempt))
                    continue
                raise AIProviderTransientError(
                    f"NVIDIA request failed after {attempt + 1} attempt(s): {exc.__class__.__name__}"
                ) from exc

            if response.status_code in RETRYABLE_STATUS_CODES:
                last_error = AIProviderTransientError(
                    f"NVIDIA temporary error ({response.status_code}): {_response_error(response)}"
                )
                if attempt < self.config.max_retries:
                    time.sleep(self.config.backoff_seconds * (2**attempt))
                    continue
                raise last_error
            if response.status_code >= 400:
                raise AIProviderResponseError(
                    f"NVIDIA request rejected ({response.status_code}): {_response_error(response)}"
                )
            return response

        raise AIProviderTransientError(
            f"NVIDIA request failed after retries: {last_error.__class__.__name__ if last_error else 'unknown error'}"
        )

    @staticmethod
    def _response_json(response: httpx.Response) -> dict[str, Any]:
        try:
            data = response.json()
        except ValueError as exc:
            raise AIProviderResponseError("NVIDIA endpoint returned invalid JSON") from exc
        if not isinstance(data, dict):
            raise AIProviderResponseError("NVIDIA endpoint returned an unexpected response shape")
        return data

    def parse_page_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        *,
        page_number: int = 1,
    ) -> str:
        if not image_bytes:
            raise AIProviderResponseError(f"Scanned PDF page {page_number} rendered an empty image")
        response = self._send(
            "POST",
            self.config.parse_url,
            files={
                "document": (
                    f"page-{page_number}.png",
                    image_bytes,
                    mime_type,
                )
            },
        )
        text = _parse_text_from_response(self._response_json(response)).strip()
        if not text:
            raise AIProviderResponseError(
                f"Nemotron Parse returned no text for scanned PDF page {page_number}"
            )
        return text

    def _chunks(self, segments: list[EvidenceSegment]) -> tuple[list[str], list[str]]:
        text = _segments_to_prompt(segments)
        if not text:
            return [], []
        size = self.config.max_input_chars
        chunks = [text[start : start + size] for start in range(0, len(text), size)]
        warnings: list[str] = []
        if len(chunks) > MAX_EXTRACTION_CHUNKS:
            chunks = chunks[:MAX_EXTRACTION_CHUNKS]
            warnings.append(
                f"Document exceeded the {MAX_EXTRACTION_CHUNKS}-chunk inference limit; remaining text was not submitted."
            )
        return chunks, warnings

    def extract_document(
        self,
        *,
        filename: str,
        document_type: str,
        segments: list[EvidenceSegment],
    ) -> StructuredExtraction:
        chunks, warnings = self._chunks(segments)
        facts = []
        obligations = []
        for index, chunk in enumerate(chunks, start=1):
            payload = {
                "model": self.config.model,
                "messages": [
                    {"role": "system", "content": _EXTRACTION_PROMPT},
                    {
                        "role": "user",
                        "content": (
                            f"Filename: {filename}\nDocument type: {document_type}\n"
                            f"Source chunk {index} of {len(chunks)}:\n{chunk}"
                        ),
                    },
                ],
                "temperature": 0.0,
                "max_tokens": 4096,
                "response_format": {"type": "json_object"},
            }
            response = self._send(
                "POST",
                f"{self.config.base_url}/chat/completions",
                json_payload=payload,
            )
            data = self._response_json(response)
            choices = data.get("choices")
            message = choices[0].get("message") if isinstance(choices, list) and choices else None
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, str) or not content.strip():
                raise AIProviderResponseError("Nemotron Lightning returned no structured content")
            try:
                structured = StructuredExtraction.model_validate(
                    json.loads(_strip_json_fence(content))
                )
            except (json.JSONDecodeError, ValidationError) as exc:
                raise AIProviderResponseError(
                    "Nemotron Lightning returned invalid structured extraction data"
                ) from exc
            facts.extend(structured.facts)
            obligations.extend(structured.obligations)
            warnings.extend(structured.warnings)
        return StructuredExtraction(facts=facts, obligations=obligations, warnings=warnings)
