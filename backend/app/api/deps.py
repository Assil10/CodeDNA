"""Shared FastAPI dependencies for settings, database access, and optional auth."""

from __future__ import annotations

import hmac
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from app.core.config import Settings
from app.db.session import DatabaseSession


def current_settings(request: Request) -> Settings:
    """Resolve settings bound to the application instance (dependency injection)."""
    settings: Settings = request.app.state.settings
    return settings


def current_database(request: Request) -> DatabaseSession:
    database: DatabaseSession = request.app.state.database
    return database


def require_auth(
    request: Request,
    settings: Annotated[Settings, Depends(current_settings)],
) -> None:
    """Enforce a bearer token equal to CODENA_SECRET_KEY when auth is enabled."""
    if not settings.auth_enabled:
        return
    expected = settings.secret_key.get_secret_value() if settings.secret_key else ""
    if not expected:
        raise HTTPException(status_code=503, detail="Authentication is not configured")
    header = request.headers.get("Authorization", "")
    supplied = header[7:] if header.startswith("Bearer ") else ""
    if not hmac.compare_digest(supplied, expected):
        raise HTTPException(
            status_code=401,
            detail="Invalid or missing API token",
            headers={"WWW-Authenticate": "Bearer"},
        )


SettingsDep = Annotated[Settings, Depends(current_settings)]
DatabaseDep = Annotated[DatabaseSession, Depends(current_database)]
