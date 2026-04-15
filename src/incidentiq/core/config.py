"""Application configuration via pydantic-settings."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, RedisDsn
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # App
    app_env: Literal["development", "staging", "production"] = "development"
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    secret_key: str = Field(..., min_length=32)

    # Database (str allows sqlite+aiosqlite:// in tests, postgres+asyncpg:// in prod)
    database_url: str = "postgresql+asyncpg://incidentiq:incidentiq@localhost:5433/incidentiq"
    db_pool_size: int = 10
    db_max_overflow: int = 20

    # Redis
    redis_url: RedisDsn = Field(default="redis://localhost:6379/0")  # type: ignore[assignment]

    # Celery
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    # Groq (free LLM API — https://console.groq.com)
    groq_api_key: str = Field(..., min_length=10)
    groq_model: str = "llama-3.3-70b-versatile"

    # Sentence-Transformers (local embeddings — no API key needed)
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_dimensions: int = 384  # all-MiniLM-L6-v2 output size

    # Investigation Agent
    agent_max_iterations: int = 10
    agent_temperature: float = 0.2

    # Logging
    log_level: str = "INFO"
    log_format: Literal["json", "console"] = "json"

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
