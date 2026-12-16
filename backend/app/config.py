"""Central settings for the FixMemory AI backend."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_name: str = "FixMemory AI API"
    app_version: str = "1.0.0"
    app_env: str = "development"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"
    allow_vercel_previews: bool = True
    rate_limit_per_minute: int = 120
    max_log_chars: int = 20000
    max_description_chars: int = 4000

    # Hindsight Cloud
    hindsight_api_key: str = ""
    hindsight_base_url: str = "https://api.hindsight.vectorize.io"
    hindsight_bank_id: str = "fixmemory-ai"
    hindsight_bench_bank_id: str = ""
    hindsight_test_bank_id: str = "fixmemory-ai-test"
    hindsight_timeout_seconds: float = 60.0
    hindsight_recall_budget: str = "mid"
    hindsight_reflect_budget: str = "mid"
    recall_max_tokens: int = 4000
    max_evidence: int = 6

    # Groq
    groq_api_key: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: float = 60.0

    # Supabase / storage
    supabase_url: str = ""
    supabase_service_key: str = ""
    storage_backend: str = "auto"
    sqlite_path: str = str(BACKEND_DIR / "fixmemory.db")

    # Data
    data_dir: str = ""
    benchmark_eval_limit: int = 12

    # Outbound HTTP
    user_agent: str = "FixMemoryAI/1.0"

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        # Local backend/.env wins over inherited shell variables (a stale shell key must not
        # override the project key). On hosts without a .env file, real env vars apply.
        return (init_settings, dotenv_settings, env_settings, file_secret_settings)

    @property
    def bench_bank_id(self) -> str:
        return self.hindsight_bench_bank_id or f"{self.hindsight_bank_id}-bench"

    @property
    def data_path(self) -> Path:
        if not self.data_dir:
            return REPO_ROOT / "data"
        path = Path(self.data_dir)
        return path if path.is_absolute() else (REPO_ROOT / path)

    @property
    def sqlite_file(self) -> Path:
        path = Path(self.sqlite_path)
        return path if path.is_absolute() else (BACKEND_DIR / path)

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def hindsight_configured(self) -> bool:
        return bool(self.hindsight_api_key.strip())

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key.strip())

    @property
    def storage_kind(self) -> str:
        forced = (self.storage_backend or "auto").strip().lower()
        if forced == "sqlite":
            return "sqlite"
        if forced == "supabase":
            return "supabase"
        return "supabase" if (self.supabase_url.strip() and self.supabase_service_key.strip()) else "sqlite"


@lru_cache
def get_settings() -> Settings:
    return Settings()
