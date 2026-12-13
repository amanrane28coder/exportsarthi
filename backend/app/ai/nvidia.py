import base64
import json
import re
import time
from typing import Any

import httpx
from pydantic import ValidationError

from app.ai.base import (
    AIProviderConfigurationError,
    AIProviderResponseError,
    AIProviderTransientError,
    ExtractedSegment,
    StructuredExtractionPayload,
)


DEFAULT_NVIDIA_MODEL = "nvidia/nemotron-3.5-lightning-30b-a3b"
DEFAULT_NVIDIA_BASE_URL = "https://integrate.api.nvidia.com/v1"
DEFAULT_NVIDIA_PARSE_URL = (
    "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-parse/parse"
)
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}
_MAX_CHUNKS = 4
_BBOX_TAG_RE = re.compile(r"<x_[\d.]+>|<y_[\d.]+>|<class_[^>]+>")

_EXTRACTION_SYSTEM_PROMPT = """You are an export fulfilment document extraction engine for ExportSarthi.
Extract ONLY facts and buyer obligations explicitly present in the provided source text.
NEVER invent rules, rates, HS codes, penalties, dates, or quotations.
NEVER supply character offsets; supply exact verbatim quoted_text copied character-for-character from the source text, plus page_number or cell_reference when shown.

Return strict JSON matching this schema:
{
  "facts": [
    {
      "field_name": "<one of: buyer_name, buyer_address, seller_name, seller_address, product_description, hs_code_candidate, quantity, quantity_unit, contract_value, currency, unit_price, destination_country, port_of_discharge, port_of_loading, incoterm, latest_shipment_date, expected_delivery_date, payment_terms, packing_condition, marking_condition, shipment_condition, required_certificate, required_inspection, buyer_penalty, amendment_instruction>",
      "proposed_value": "<value as written>",
      "normalized_value": "<optional normalized value such as ISO date YYYY-MM-DD or decimal string>",
      "confidence": 0.9,
      "quoted_text": "<exact verbatim substring from source text>",
      "page_number": 1,
      "cell_reference": "Sheet1!B2 or null"
    }
  ],
  "obligations": [
    {
      "obligation_type": "<quantitative|logistics|documentary|financial|packaging|timing|compliance|amendment|other>",
      "requirement": "<concise requirement statement>",
      "severity": "<block|warning|info>",
      "evidence_required": ["<document type>"],
      "quoted_text": "<exact verbatim substring from source text>",
      "page_number": 1,
      "cell_reference": "Sheet1!B2 or null",
      "is_amendment": false,
      "amendment_summary": null
    }
  ],
  "warnings": []
}"""


def _strip_json_fences(raw_text: str) -> str:
    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _extract_parse_text(payload: dict[str, Any]) -> str:
    """Normalize text returned by Nemotron Parse endpoints."""
    data = payload.get("data")
    if isinstance(data, list):
        parts: list[str] = []
        for item in data:
            if not isinstance(item, dict):
                continue
            if isinstance(item.get("text"), str) and item["text"].strip():
                parts.append(item["text"].strip())
            elif isinstance(item.get("content"), str) and item["content"].strip():
                parts.append(item["content"].strip())
            elif isinstance(item.get("markdown"), str) and item["markdown"].strip():
                parts.append(item["markdown"].strip())
            elif isinstance(item.get("bboxes"), list):
                for box in item["bboxes"]:
                    if isinstance(box, dict) and isinstance(box.get("text"), str):
                        parts.append(box["text"].strip())
        if parts:
            return _BBOX_TAG_RE.sub("", "\n".join(parts)).strip()

    choices = payload.get("choices")
    if isinstance(choices, list) and choices:
        message = choices[0].get("message") if isinstance(choices[0], dict) else None
        if isinstance(message, dict) and isinstance(message.get("content"), str):
            return _BBOX_TAG_RE.sub("", message["content"]).strip()

    if isinstance(payload.get("text"), str):
        return _BBOX_TAG_RE.sub("", payload["text"]).strip()
    return ""


def _extract_error_message(response: httpx.Response) -> str:
    try:
        body = response.json()
    except ValueError:
        return response.text[:300] or f"HTTP {response.status_code}"
    if isinstance(body, dict):
        if isinstance(body.get("detail"), str):
            return body["detail"]
        error = body.get("error")
        if isinstance(error, dict) and isinstance(error.get("message"), str):
            return error["message"]
        if isinstance(error, str):
            return error
        if isinstance(body.get("message"), str):
            return body["message"]
    return f"HTTP {response.status_code}"


class NvidiaProvider:
    """Hosted NVIDIA inference adapter for Nemotron LLM and Nemotron Parse."""

    def __init__(
        self,
        *,
        api_key: str,
        model: str = DEFAULT_NVIDIA_MODEL,
        base_url: str = DEFAULT_NVIDIA_BASE_URL,
        parse_url: str = DEFAULT_NVIDIA_PARSE_URL,
        timeout_seconds: float = 45.0,
        max_retries: int = 2,
        max_input_chars: int = 32000,
        backoff_seconds: float = 0.75,
        client: httpx.Client | None = None,
    ) -> None:
        if not api_key.strip():
            raise AIProviderConfigurationError(
                "AI_PROVIDER_API_KEY is required when AI_PROVIDER=nvidia"
            )
        self.api_key = api_key.strip()
        self.model = model.strip() or DEFAULT_NVIDIA_MODEL
        self.base_url = base_url.rstrip("/")
        self.parse_url = parse_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(0, max_retries)
        self.max_input_chars = max(1000, max_input_chars)
        self.backoff_seconds = max(0.0, backoff_seconds)
        self._external_client = client

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _post_json(self, url: str, payload: dict[str, Any]) -> dict[str, Any]:
        last_error: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                if self._external_client is not None:
                    response = self._external_client.post(
                        url,
                        headers=self._headers(),
                        json=payload,
                        timeout=self.timeout_seconds,
                    )
                else:
                    with httpx.Client(timeout=self.timeout_seconds) as client:
                        response = client.post(
                            url,
                            headers=self._headers(),
                            json=payload,
                        )
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2**attempt))
                    continue
                raise AIProviderTransientError(
                    f"NVIDIA request failed after {self.max_retries + 1} attempt(s): {exc.__class__.__name__}"
                ) from exc

            if response.status_code in _RETRYABLE_STATUS_CODES:
                message = _extract_error_message(response)
                last_error = AIProviderTransientError(
                    f"NVIDIA temporary error ({response.status_code}): {message}"
                )
                if attempt < self.max_retries:
                    time.sleep(self.backoff_seconds * (2**attempt))
                    continue
                raise last_error

            if response.status_code >= 400:
                message = _extract_error_message(response)
                raise AIProviderResponseError(
                    f"NVIDIA request rejected ({response.status_code}): {message}"
                )

            try:
                decoded = response.json()
            except ValueError as exc:
                raise AIProviderResponseError(
                    "NVIDIA endpoint returned non-JSON response"
                ) from exc
            if not isinstance(decoded, dict):
                raise AIProviderResponseError(
                    "NVIDIA endpoint returned unexpected JSON payload type"
                )
            return decoded

        raise AIProviderTransientError(f"NVIDIA request failed: {last_error}")

    def parse_page_image(
        self,
        image_bytes: bytes,
        mime_type: str = "image/png",
        *,
        page_number: int = 1,
    ) -> str:
        if not image_bytes:
            return ""
        encoded = base64.b64encode(image_bytes).decode("ascii")
        payload = {
            "input": [
                {
                    "type": "image_url",
                    "url": f"data:{mime_type};base64,{encoded}",
                }
            ],
            "tool_name": "markdown_bbox",
        }
        response = self._post_json(self.parse_url, payload)
        text = _extract_parse_text(response)
        if not text:
            raise AIProviderResponseError(
                f"Nemotron Parse returned empty text for page {page_number}"
            )
        return text

    def _chunk_segments(
        self,
        segments: list[ExtractedSegment],
    ) -> tuple[list[str], list[str]]:
        chunks: list[str] = []
        warnings: list[str] = []
        current_parts: list[str] = []
        current_len = 0

        for segment in segments:
            header = f"[{segment.location_label or 'section'}"
            if segment.page_number is not None:
                header += f" | page {segment.page_number}"
            header += "]\n"
            body = segment.text.strip()
            if not body:
                continue
            block = f"{header}{body}"
            if len(block) > self.max_input_chars:
                block = block[: self.max_input_chars]
                warnings.append(
                    f"Segment '{segment.location_label or 'text'}' exceeded {self.max_input_chars} characters and was truncated for bounded AI inference."
                )
            if current_parts and current_len + len(block) + 2 > self.max_input_chars:
                chunks.append("\n\n".join(current_parts))
                current_parts = []
                current_len = 0
                if len(chunks) >= _MAX_CHUNKS:
                    warnings.append(
                        f"Document exceeded {_MAX_CHUNKS} bounded AI chunks; remaining pages were not sent to inference."
                    )
                    break
            current_parts.append(block)
            current_len += len(block) + 2

        if current_parts and len(chunks) < _MAX_CHUNKS:
            chunks.append("\n\n".join(current_parts))
        return chunks, warnings

    def extract_document(
        self,
        *,
        filename: str,
        document_type: str,
        segments: list[ExtractedSegment],
    ) -> StructuredExtractionPayload:
        chunks, chunk_warnings = self._chunk_segments(segments)
        if not chunks:
            return StructuredExtractionPayload(warnings=chunk_warnings)

        merged_facts = []
        merged_obligations = []
        merged_warnings = list(chunk_warnings)

        for index, chunk in enumerate(chunks, start=1):
            user_prompt = (
                f"Document filename: {filename}\n"
                f"Document type: {document_type}\n"
                f"Chunk {index} of {len(chunks)}:\n\n{chunk}"
            )
            payload = {
                "model": self.model,
                "messages": [
                    {"role": "system", "content": _EXTRACTION_SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.0,
                "max_tokens": 4096,
                "response_format": {"type": "json_object"},
                "chat_template_kwargs": {"enable_thinking": False},
            }
            response = self._post_json(f"{self.base_url}/chat/completions", payload)
            choices = response.get("choices")
            if not isinstance(choices, list) or not choices:
                raise AIProviderResponseError("NVIDIA chat completion returned no choices")
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            content = message.get("content") if isinstance(message, dict) else None
            if not isinstance(content, str) or not content.strip():
                raise AIProviderResponseError("NVIDIA chat completion returned empty content")

            raw_json = _strip_json_fences(content)
            try:
                parsed_dict = json.loads(raw_json)
                parsed = StructuredExtractionPayload.model_validate(parsed_dict)
            except (ValueError, ValidationError) as exc:
                raise AIProviderResponseError(
                    "NVIDIA extraction output was not valid structured JSON"
                ) from exc

            merged_facts.extend(parsed.facts)
            merged_obligations.extend(parsed.obligations)
            merged_warnings.extend(parsed.warnings)

        return StructuredExtractionPayload(
            facts=merged_facts,
            obligations=merged_obligations,
            warnings=merged_warnings,
        )
