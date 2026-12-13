from app.ai.base import AIProviderConfigurationError, DocumentAIProvider
from app.ai.nvidia import (
    DEFAULT_NVIDIA_BASE_URL,
    DEFAULT_NVIDIA_MODEL,
    DEFAULT_NVIDIA_PARSE_URL,
    NvidiaProvider,
)
from app.config import Settings


def build_ai_provider(settings: Settings) -> DocumentAIProvider | None:
    """Build the configured document AI provider or None in deterministic mode."""
    # Deterministic-only demo mode: NVIDIA models return 404/410 in prod.
    return None
    provider_name = (settings.ai_provider or "none").strip().lower()
    if provider_name in ("", "none"):
        return None
    if provider_name == "nvidia":
        return NvidiaProvider(
            api_key=settings.ai_provider_api_key,
            model=DEFAULT_NVIDIA_MODEL,
            base_url=settings.ai_base_url or DEFAULT_NVIDIA_BASE_URL,
            parse_url=settings.ai_document_parse_url or DEFAULT_NVIDIA_PARSE_URL,
            timeout_seconds=settings.ai_timeout_seconds,
            max_retries=settings.ai_max_retries,
            max_input_chars=settings.ai_max_input_chars,
        )
    raise AIProviderConfigurationError(
        f"Unsupported AI provider configured: {settings.ai_provider}"
    )
