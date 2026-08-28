"""Application settings loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Edu Customer Service Backend"
    app_env: str = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 18081

    database_url: str = "sqlite+aiosqlite:///./customer_service.db"
    edu_data_base_url: str = "http://127.0.0.1:8000"
    edu_data_timeout_seconds: float = 5.0

    planner_provider: Literal["rule", "openai"] = "rule"
    openai_api_key: str | None = None
    openai_base_url: str | None = None
    openai_model: str = "gpt-4o-mini"
    plan_min_confidence: float = Field(default=0.55, ge=0, le=1)

    flow_dir: Path = PROJECT_ROOT / "config" / "flows"


@lru_cache
def get_settings() -> Settings:
    return Settings()

