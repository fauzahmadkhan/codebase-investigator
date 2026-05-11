from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Codebase Investigator"
    environment: str = "development"
    host: str = "0.0.0.0"
    port: int = 8000

    xai_api_key: str | None = None
    xai_model: str = "grok-4.3"
    mock_llm_mode: bool = False
    github_token: str | None = None

    max_index_files: int = 300
    max_file_bytes: int = 200_000
    max_total_chars: int = 2_000_000
    request_timeout_seconds: float = 45.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
