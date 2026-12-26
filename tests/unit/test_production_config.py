"""Unit tests for production security configuration validation."""

import secrets

import pytest

from app.core.config import Settings


def test_production_rejects_missing_default_and_weak_jwt_secrets() -> None:
    """Production must fail fast on missing, default, short (<32), or low-entropy secrets."""
    for bad_key in (
        "",
        "dev-only-insecure-secret-change-in-production",
        "replace-with-a-32-byte-random-secret",
        "too-short-secret-123",
        "a" * 32,
    ):
        prod = Settings(environment="production", jwt_secret_key=bad_key)
        with pytest.raises(RuntimeError, match="JWT_SECRET_KEY"):
            prod.validate_production_security()


def test_production_accepts_strong_random_jwt_secret() -> None:
    """Production passes validation with a 32+ char high-entropy random secret."""
    strong_key = secrets.token_urlsafe(32)
    valid_prod = Settings(environment="production", jwt_secret_key=strong_key)
    valid_prod.validate_production_security()


def test_development_configuration_remains_functional() -> None:
    """Development mode remains functional with default settings."""
    dev_settings = Settings(environment="development")
    dev_settings.validate_production_security()
