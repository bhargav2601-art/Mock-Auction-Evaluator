from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict

_parents = Path(__file__).resolve().parents
# Locally: backend/app/config.py -> parents[2] is repo root.
# In Docker (WORKDIR /app, backend/ copied into /app): parents[2] is "/" -> use /app (parents[1]).
PROJECT_ROOT = _parents[1] if _parents[2] == Path("/") else _parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_DIR = DATA_DIR / "raw"
PROCESSED_DATA_DIR = DATA_DIR / "processed"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "IPL Squad Intelligence API"
    app_version: str = "1.0.0"
    environment: str = "development"
    debug: bool = False

    # Database: PostgreSQL recommended in production; SQLite supported seamlessly for local dev
    database_url: str = f"sqlite:///{PROCESSED_DATA_DIR / 'ipl_intelligence.db'}"

    # Redis cache (optional - falls back cleanly to bounded in-memory TTL cache)
    redis_url: str = "redis://localhost:6379/0"
    cache_enabled: bool = True
    cache_ttl_seconds: int = 300

    # Security / CORS
    # Strip trailing slashes automatically; allow Vercel, Cloudflare Pages, and Cloudflare Workers HTTPS origins
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    cors_origin_regex: str = r"^https://[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*\.(?:vercel\.app|pages\.dev|workers\.dev)$"
    api_rate_limit: str = "120/minute"
    max_upload_size_mb: int = 10

    # Optional AI API (never required for numerical scoring or evaluation)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"

    # Methodology constants (immutable default version)
    default_methodology_version: str = "IPL-SI-v1.0"
    default_overseas_xi_limit: int = 4
    default_overseas_squad_limit: int = 8
    default_min_squad_size: int = 18
    default_max_squad_size: int = 25
    default_purse_crore: float = 120.0
    default_min_bowling_options: int = 5
    default_simulation_iterations: int = 5000

    # Exact fixed player rating weights (sum = 1.00)
    weight_recent_12m: float = 0.35
    weight_last_3_ipl: float = 0.25
    weight_other_t20: float = 0.20
    weight_career_t20: float = 0.10
    weight_international_t20: float = 0.10

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip().rstrip("/") for o in self.cors_origins.split(",") if o.strip()]

    @property
    def normalized_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url


@lru_cache
def get_settings() -> Settings:
    RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)
    return Settings()
