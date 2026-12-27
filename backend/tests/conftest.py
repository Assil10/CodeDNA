"""Shared pytest fixtures."""

from __future__ import annotations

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
