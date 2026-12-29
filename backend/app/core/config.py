"""Typed application configuration loaded from environment variables.

Configuration is immutable by convention and injected where needed so tests can
construct isolated settings without mutating process-global state.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BeforeValidator, Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

EnvironmentName = Literal["dev", "test", "prod"]


def _lowercase(value: object) -> object:
    """Accept case-insensitive env values such as CODENA_ENVIRONMENT=PROD."""
    return value.lower() if isinstance(value, str) else value


class Settings(BaseSettings):
    """Validated runtime settings for the CodeDNA backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="CODENA_",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "CodeDNA"
    environment: Annotated[EnvironmentName, BeforeValidator(_lowercase)] = "dev"
    debug: bool = False
    log_level: str = "INFO"
    api_prefix: str = "/api/v1"

    database_url: str = "postgresql+psycopg://codena:codena@localhost:5432/codena"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str | None = None
    celery_result_backend: str | None = None

    artifact_root: Path = Path("artifacts")
    clone_root: Path = Path("repos")

    # Resource limits for untrusted repositories.
    max_repo_size_mb: int = Field(default=500, ge=1, le=10_000)
    max_commits_per_analysis: int = Field(default=10_000, ge=1, le=200_000)
    max_files_per_snapshot: int = Field(default=20_000, ge=1, le=200_000)
    clone_timeout_seconds: int = Field(default=300, ge=5, le=3_600)
    allowed_clone_hosts: Annotated[tuple[str, ...], NoDecode] = (
        "github.com",
        "gitlab.com",
        "bitbucket.org",
    )

    cors_origins: Annotated[tuple[str, ...], NoDecode] = (
        "http://localhost:5173",
        "http://localhost:3000",
    )
    analysis_mode: Literal["sync", "celery"] = "sync"
    auth_enabled: bool = False
    secret_key: SecretStr | None = None

    @field_validator("log_level")
    @classmethod
    def normalize_lower(cls, value: str) -> str:
        return value.lower()

    @field_validator("allowed_clone_hosts", "cors_origins", mode="before")
    @classmethod
    def parse_comma_separated(cls, value: object) -> object:
        if isinstance(value, str):
            return tuple(item.strip() for item in value.split(",") if item.strip())
        return value

    @model_validator(mode="after")
    def validate_auth_requirements(self) -> Settings:
        if (self.auth_enabled or self.environment == "prod") and self.secret_key is None:
            raise ValueError(
                "CODENA_SECRET_KEY is required when auth is enabled or environment=prod"
            )
        return self

    @property
    def broker_url(self) -> str:
        return self.celery_broker_url or self.redis_url

    @property
    def result_backend_url(self) -> str:
        return self.celery_result_backend or self.redis_url


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings; tests should construct Settings directly."""
    return Settings()
