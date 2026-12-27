"""Application settings managed via pydantic-settings."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed, environment-driven configuration for Twiggy Genie."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "Twiggy Genie"
    app_version: str = "0.1.0"
    environment: Literal["development", "testing", "production"] = "development"
    database_url: str = "sqlite+aiosqlite:///./twiggy_genie.db"
    log_level: str = "INFO"
    dataset_dir: Path = Path("twiggy_genie_v1")
    api_v1_prefix: str = "/api/v1"
    high_value_order_threshold: int = 2000
    confirmation_expire_minutes: int = 10
    jwt_secret_key: str = "dev-only-insecure-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    enable_eval_endpoint: bool = True
    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"
    groq_base_url: str = "https://api.groq.com/openai/v1"

    def validate_production_security(self) -> None:
        """Fail fast if production is started with an insecure, short, or low-entropy JWT secret."""
        if self.environment == "production":
            weak_defaults = {
                "",
                "dev-only-insecure-secret-change-in-production",
                "replace-with-a-32-byte-random-secret",
                "secret",
                "changeme",
            }
            key = self.jwt_secret_key.strip()
            if key in weak_defaults or len(key) < 32 or len(set(key)) < 10:
                raise RuntimeError(
                    "JWT_SECRET_KEY must be a strong random secret (>=32 chars, high entropy) in production."
                )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()

