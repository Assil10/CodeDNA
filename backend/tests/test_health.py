"""API tests for health and configuration endpoints."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "CodeDNA"
    assert payload["environment"] == "test"
    assert payload["version"] == "0.1.0"


def test_config_summary_exposes_only_safe_fields(client: TestClient) -> None:
    response = client.get("/api/v1/health/config")
    assert response.status_code == 200
    payload = response.json()
    assert payload["supported_languages"] == ["python", "javascript", "typescript"]
    assert payload["allowed_clone_hosts"] == ["github.com"]
    assert payload["max_commits_per_analysis"] == 10000
    for forbidden in ("database_url", "redis_url", "secret_key", "artifact_root"):
        assert forbidden not in payload


def test_unknown_route_returns_404(client: TestClient) -> None:
    assert client.get("/api/v1/does-not-exist").status_code == 404


def test_cors_allows_configured_origin(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


def test_cors_does_not_allow_unconfigured_origin(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


def test_openapi_schema_available(client: TestClient) -> None:
    response = client.get("/openapi.json")
    assert response.status_code == 200
    assert "/api/v1/health" in response.json()["paths"]
