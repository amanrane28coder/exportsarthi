from pydantic_settings import BaseSettings, SettingsConfigDict

from app.modules.vachan_amendments.extraction import (
    DEFAULT_LIGHTNING_MODEL,
    DEFAULT_NVIDIA_BASE_URL,
    DEFAULT_NVIDIA_PARSE_URL,
    AIProviderConfigurationError,
    NvidiaConfig,
    NvidiaProvider,
)
from app.modules.vachan_amendments.repository import adapt_repository
from app.modules.vachan_amendments.service import VachanService
from app.repository import Repository


class VachanRuntimeSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    ai_provider: str = "none"
    ai_provider_api_key: str = ""
    ai_model: str = DEFAULT_LIGHTNING_MODEL
    ai_base_url: str = DEFAULT_NVIDIA_BASE_URL
    ai_document_parse_url: str = DEFAULT_NVIDIA_PARSE_URL
    ai_timeout_seconds: float = 45.0
    ai_max_retries: int = 2
    ai_max_input_chars: int = 24000
    ai_max_pdf_pages: int = 20
    max_upload_mb: int = 25


def build_vachan_service(
    repository: Repository,
    settings: VachanRuntimeSettings | None = None,
) -> VachanService:
    config = settings or VachanRuntimeSettings()
    provider_name = config.ai_provider.strip().lower()
    provider = None
    if provider_name == "nvidia":
        provider = NvidiaProvider(
            NvidiaConfig(
                api_key=config.ai_provider_api_key,
                model=config.ai_model or DEFAULT_LIGHTNING_MODEL,
                base_url=config.ai_base_url or DEFAULT_NVIDIA_BASE_URL,
                parse_url=config.ai_document_parse_url or DEFAULT_NVIDIA_PARSE_URL,
                timeout_seconds=config.ai_timeout_seconds,
                max_retries=config.ai_max_retries,
                max_input_chars=config.ai_max_input_chars,
            )
        )
    elif provider_name not in {"", "none"}:
        raise AIProviderConfigurationError(
            f"Unsupported AI_PROVIDER value for Vachan: {config.ai_provider}"
        )

    return VachanService(
        adapt_repository(repository),
        ai_provider=provider,
        max_upload_bytes=max(1, config.max_upload_mb) * 1024 * 1024,
        max_pdf_pages=config.ai_max_pdf_pages,
    )
