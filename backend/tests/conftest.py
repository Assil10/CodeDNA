"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app


@pytest.fixture()
def test_settings() -> Settings:
    return Settings(
        environment="test",
        log_level="WARNING",
        allowed_clone_hosts=("github.com",),
        cors_origins=("http://localhost:5173",),
    )


@pytest.fixture()
def client(test_settings: Settings) -> TestClient:
    with TestClient(create_app(test_settings)) as test_client:
        yield test_client


@pytest.fixture()
def analysis_settings(tmp_path: Path) -> Settings:
    """Isolated SQLite + filesystem settings for full-pipeline and API tests."""
    return Settings(
        _env_file=None,
        environment="test",
        log_level="WARNING",
        database_url=f"sqlite:///{tmp_path / 'codena.db'}",
        artifact_root=tmp_path / "artifacts",
        clone_root=tmp_path / "imports",
        allowed_clone_hosts=("github.com",),
        cors_origins=("http://localhost:5173",),
        analysis_mode="sync",
    )


@pytest.fixture()
def analysis_client(analysis_settings: Settings) -> TestClient:
    with TestClient(create_app(analysis_settings)) as test_client:
        yield test_client
