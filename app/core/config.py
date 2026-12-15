from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application configuration loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = Field(default="development")
    log_level: str = Field(default="INFO")

    database_url: str = Field(
        default="postgresql+psycopg://agente_cv:agente_cv_local_dev@localhost:5432/agente_cv"
    )

    gemini_api_key: str = Field(default="")
    gemini_model: str = Field(default="gemini-3.5-flash-lite")

    telegram_bot_token: str = Field(default="")
    telegram_chat_id: str = Field(default="")

    master_profile_path: Path = Field(default=Path("data/perfil_maestro.json"))
    viability_threshold: int = Field(default=70, ge=0, le=100)

    templates_dir: Path = Field(default=Path("templates/cv"))
    generated_pdfs_dir: Path = Field(default=Path("storage/generated_pdfs"))

    gmail_credentials_path: Path = Field(default=Path("storage/credentials/client_secret.json"))
    gmail_token_path: Path = Field(default=Path("storage/credentials/token.json"))

    scheduler_enabled: bool = Field(default=False)
    scheduler_scan_interval_minutes: int = Field(default=360, ge=5)
    scheduler_poll_telegram_seconds: int = Field(default=60, ge=10)


@lru_cache
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
