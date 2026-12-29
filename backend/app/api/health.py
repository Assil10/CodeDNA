"""Liveness and non-sensitive configuration endpoints."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app import __version__
from app.core.config import EnvironmentName, Settings
from app.core.constants import SUPPORTED_LANGUAGES

router = APIRouter(tags=["health"])


def current_settings(request: Request) -> Settings:
    """Resolve settings bound to the application instance (dependency injection)."""
    settings: Settings = request.app.state.settings
    return settings


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str
    version: str
    environment: EnvironmentName


class ConfigSummaryResponse(BaseModel):
    api_prefix: str
    supported_languages: tuple[str, ...]
    max_repo_size_mb: int
    max_commits_per_analysis: int
    max_files_per_snapshot: int
    clone_timeout_seconds: int
    allowed_clone_hosts: tuple[str, ...]
    analysis_mode: str
    auth_enabled: bool


@router.get("/health", response_model=HealthResponse)
def health(settings: Annotated[Settings, Depends(current_settings)]) -> HealthResponse:
    return HealthResponse(
        service=settings.app_name,
        version=__version__,
        environment=settings.environment,
    )


@router.get("/health/config", response_model=ConfigSummaryResponse)
def config_summary(
    settings: Annotated[Settings, Depends(current_settings)],
) -> ConfigSummaryResponse:
    """Expose only non-sensitive capabilities and analysis limits."""
    return ConfigSummaryResponse(
        api_prefix=settings.api_prefix,
        supported_languages=SUPPORTED_LANGUAGES,
        max_repo_size_mb=settings.max_repo_size_mb,
        max_commits_per_analysis=settings.max_commits_per_analysis,
        max_files_per_snapshot=settings.max_files_per_snapshot,
        clone_timeout_seconds=settings.clone_timeout_seconds,
        allowed_clone_hosts=settings.allowed_clone_hosts,
        analysis_mode=settings.analysis_mode,
        auth_enabled=settings.auth_enabled,
    )
