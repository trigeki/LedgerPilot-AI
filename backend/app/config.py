"""Application configuration loaded from environment variables / `.env`.

Secrets (API keys, tokens) are only ever read from the environment and are never
returned by any API endpoint or written to logs.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    database_url: str = f"sqlite:///{BACKEND_ROOT / 'data' / 'ledgerpilot.db'}"
    upload_dir: Path = BACKEND_ROOT / "data" / "uploads"
    max_upload_mb: int = Field(default=10, ge=1, le=100)
    cors_origins: str = "http://localhost:3000"

    # Optional bearer token protecting every /api route except /api/health.
    api_token: SecretStr | None = None

    # --- AI provider -------------------------------------------------------
    ai_provider: Literal["mock", "openai", "anthropic", "local"] = "mock"
    ai_timeout_seconds: float = Field(default=30.0, gt=0)
    ai_max_retries: int = Field(default=1, ge=0, le=5)
    ai_categorize_batch_size: int = Field(default=20, ge=1, le=100)

    openai_api_key: SecretStr | None = None
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-5-mini"

    anthropic_api_key: SecretStr | None = None
    anthropic_base_url: str = "https://api.anthropic.com/v1"
    anthropic_model: str = "claude-sonnet-5-5"

    # Any OpenAI-compatible server: Ollama, LM Studio, vLLM, llama.cpp ...
    local_base_url: str = "http://localhost:11434/v1"
    local_model: str = "llama3.1"
    local_strict_schema: bool = False  # many local servers only support json_object mode

    # Pricing is deliberately NOT hard-coded: provider prices change. Set these
    # from your provider's pricing page to enable cost estimates (USD per 1M tokens).
    ai_input_cost_per_mtok: float | None = None
    ai_output_cost_per_mtok: float | None = None

    # --- Business -------------------------------------------------------------
    # Tells the AI which side of an invoice the business is on (income vs expense).
    business_name: str = ""
    base_currency: str = Field(default="USD", min_length=3, max_length=3)

    # --- Bookkeeping policy -------------------------------------------------
    review_confidence_threshold: float = Field(default=0.80, ge=0, le=1)
    duplicate_window_days: int = Field(default=3, ge=0, le=60)
    duplicate_score_threshold: float = Field(default=0.80, ge=0, le=1)
    reconciliation_date_window_days: int = Field(default=45, ge=0, le=365)
    max_document_chars: int = Field(default=20_000, ge=1_000)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def active_model(self) -> str:
        return {
            "mock": "mock-deterministic-v1",
            "openai": self.openai_model,
            "anthropic": self.anthropic_model,
            "local": self.local_model,
        }[self.ai_provider]


@lru_cache
def get_settings() -> Settings:
    return Settings()
