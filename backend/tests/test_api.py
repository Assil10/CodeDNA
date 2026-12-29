"""FastAPI analysis, repository, graph, report, and auth endpoint tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.git_helpers import build_history_repository


def _start_run(client: TestClient, repo_path: Path) -> dict[str, object]:
    response = client.post(
        "/api/v1/analyses",
        json={"source": {"kind": "local", "value": str(repo_path)}},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_full_api_workflow(analysis_client: TestClient, analysis_settings: Settings) -> None:
    repo_path = build_history_repository(
        analysis_settings.clone_root / "api-repo", commits=28, files=7
    )
    run = _start_run(analysis_client, repo_path)
    run_id = str(run["id"])
    assert run["status"] == "succeeded"
    assert run["commit_sha"]

    health = analysis_client.get("/api/v1/health/config")
    assert health.status_code == 200
    assert health.json()["analysis_mode"] == "sync"

    repos = analysis_client.get("/api/v1/repositories")
    assert repos.status_code == 200
    assert len(repos.json()) == 1
    assert repos.json()[0]["name"] == "api-repo"
    assert "source_value" not in repos.json()[0]
    assert str(analysis_settings.clone_root) not in repos.text

    repo_id = str(repos.json()[0]["id"])
    assert analysis_client.get(f"/api/v1/repositories/{repo_id}").status_code == 200
    assert analysis_client.get("/api/v1/repositories/missing").status_code == 404

    detail = analysis_client.get(f"/api/v1/runs/{run_id}")
    assert detail.status_code == 200
    body = detail.json()
    assert len(body["file_metrics"]) >= 7
    assert len(body["co_changes"]) > 0
    assert len(body["findings"]) > 0
    assert body["findings"][0]["grounded_explanation"]["summary"]
    assert body["ml_experiment"]["experiment"]["status"] in ("evaluated", "insufficient_data")
    assert len(body["artifacts"]) == 6

    commits = analysis_client.get(f"/api/v1/runs/{run_id}/commits", params={"limit": 5})
    assert commits.status_code == 200
    assert len(commits.json()) == 5
    assert len(commits.json()[0]["sha"]) == 40

    findings = analysis_client.get(
        f"/api/v1/runs/{run_id}/findings", params={"category": "hotspot"}
    )
    assert findings.status_code == 200
    assert all(f["category"] == "hotspot" for f in findings.json())

    predictions = analysis_client.get(f"/api/v1/runs/{run_id}/predictions")
    assert predictions.status_code == 200
    assert "prediction_explanations" in predictions.json()

    for level in ("file", "package"):
        typed = analysis_client.get(
            f"/api/v1/runs/{run_id}/graph", params={"level": level, "format": "typed"}
        )
        assert typed.status_code == 200
        assert typed.json()["aggregation"] == level
        cytoscape = analysis_client.get(
            f"/api/v1/runs/{run_id}/graph", params={"level": level, "format": "cytoscape"}
        )
        assert cytoscape.status_code == 200
        assert "elements" in cytoscape.json()

    report_json = analysis_client.get(f"/api/v1/runs/{run_id}/report", params={"format": "json"})
    assert report_json.status_code == 200
    assert report_json.json()["run_id"] == run_id
    report_pdf = analysis_client.get(f"/api/v1/runs/{run_id}/report", params={"format": "pdf"})
    assert report_pdf.status_code == 200
    assert report_pdf.content.startswith(b"%PDF-")
    assert "attachment" in report_pdf.headers["content-disposition"]

    rerun = analysis_client.post(f"/api/v1/repositories/{repo_id}/analyses")
    assert rerun.status_code == 201
    assert rerun.json()["id"] != run_id
    assert rerun.json()["status"] == "succeeded"
    assert analysis_client.get("/api/v1/runs", params={"limit": 2}).status_code == 200


def test_invalid_source_and_unknown_run(analysis_client: TestClient) -> None:
    bad = analysis_client.post(
        "/api/v1/analyses",
        json={"source": {"kind": "remote", "value": "https://evil.example/repo.git"}},
    )
    assert bad.status_code == 400
    assert "Allowed" in bad.json()["detail"] or "host" in bad.json()["detail"].lower()
    assert analysis_client.get("/api/v1/runs/does-not-exist").status_code == 404
    assert analysis_client.get("/api/v1/runs/does-not-exist/graph").status_code == 404
    assert analysis_client.get("/api/v1/runs/does-not-exist/report").status_code == 404


def test_auth_required_when_enabled(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        environment="test",
        log_level="WARNING",
        database_url=f"sqlite:///{tmp_path / 'auth.db'}",
        artifact_root=tmp_path / "artifacts",
        clone_root=tmp_path / "imports",
        auth_enabled=True,
        secret_key="top-secret-test-token",
    )
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/v1/health").status_code == 200
        assert client.get("/api/v1/repositories").status_code == 401
        assert (
            client.get(
                "/api/v1/repositories", headers={"Authorization": "Bearer wrong"}
            ).status_code
            == 401
        )
        assert (
            client.get(
                "/api/v1/repositories",
                headers={"Authorization": "Bearer top-secret-test-token"},
            ).status_code
            == 200
        )
