from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read from the environment (12-factor)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    log_level: str = "INFO"
    cors_origins: str = "http://localhost:3000"

    database_url: str = "postgresql+psycopg://career:career@localhost:5432/career"

    anthropic_api_key: str = Field(default="", repr=False)
    llm_model: str = "claude-opus-5-5"
    extraction_model: str = "claude-opus-5-5"
    chat_effort: str = "medium"

    embedding_cache_dir: str | None = None

    max_upload_bytes: int = 5 * 1024 * 1024
    max_document_chars: int = 60_000

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
