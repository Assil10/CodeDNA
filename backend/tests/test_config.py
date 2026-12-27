"""Tests for typed configuration and validation rules."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_defaults_are_safe_for_development() -> None:
    settings = Settings(_env_file=None)
    assert settings.app_name == "CodeDNA"
    assert settings.environment == "dev"
    assert settings.auth_enabled is False
    assert "github.com" in settings.allowed_clone_hosts
    assert settings.broker_url == settings.redis_url
    assert settings.result_backend_url == settings.redis_url


def test_environment_variables_and_comma_lists(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CODENA_ENVIRONMENT", "TEST")
    monkeypatch.setenv("CODENA_ALLOWED_CLONE_HOSTS", "github.com, git.example.org")
    monkeypatch.setenv("CODENA_MAX_REPO_SIZE_MB", "128")
    monkeypatch.setenv("CODENA_CELERY_BROKER_URL", "redis://localhost:6379/9")

    settings = Settings(_env_file=None)
    assert settings.environment == "test"
    assert settings.allowed_clone_hosts == ("github.com", "git.example.org")
    assert settings.max_repo_size_mb == 128
    assert settings.broker_url == "redis://localhost:6379/9"


def test_secret_required_when_auth_enabled() -> None:
    with pytest.raises(ValidationError, match="CODENA_SECRET_KEY"):
        Settings(_env_file=None, auth_enabled=True)


def test_secret_required_in_production() -> None:
    with pytest.raises(ValidationError, match="CODENA_SECRET_KEY"):
        Settings(_env_file=None, environment="prod")


def test_secret_key_is_not_plain_text() -> None:
    settings = Settings(_env_file=None, auth_enabled=True, secret_key="super-secret")
    assert "super-secret" not in repr(settings.secret_key)
    assert settings.secret_key is not None
    assert settings.secret_key.get_secret_value() == "super-secret"


@pytest.mark.parametrize("field", ["max_repo_size_mb", "max_commits_per_analysis"])
def test_resource_limits_cannot_be_zero(field: str) -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: 0})
