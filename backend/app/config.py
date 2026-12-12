from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    demo_mode: bool = True
    cors_origins: str = "http://localhost:5173"
    supabase_url: str = ""
    supabase_db_url: str = ""
    supabase_secret_key: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "shipment-documents"
    max_upload_mb: int = 25
    ai_provider: str = "none"
    ai_provider_api_key: str = ""
    ai_model: str = ""
    ai_base_url: str = "https://integrate.api.nvidia.com/v1"
    ai_document_parse_url: str = "https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-parse/parse"
    ai_timeout_seconds: float = 45.0
    ai_max_retries: int = 2
    ai_max_input_chars: int = 32000
    ai_max_pdf_pages: int = 20


@lru_cache
def get_settings() -> Settings:
    return Settings()
