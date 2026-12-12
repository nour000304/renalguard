"""Application configuration for RenalGuard AI."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
DEFAULT_DB_URL = f"sqlite:///{(BASE_DIR / 'data' / 'renalguard.db').as_posix()}"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = DEFAULT_DB_URL
    llm_provider: str = "offline"  # "offline" | "openai"
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    require_clinician_approval: bool = True

    data_dir: Path = BASE_DIR / "data"
    samples_dir: Path = BASE_DIR / "samples"
    frontend_dir: Path = BASE_DIR / "frontend"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.samples_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
