"""Cross-module integration invariants across the full API pipeline (M9)."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.redaction import redact_secrets
from tests.git_helpers import build_history_repository, commit_env, run_git, write_file

SECRET_TOKEN = "sk-" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4"
SECRET_MARKER = "[REDACTED_API_KEY]"


def _build_repo(root: Path) -> Path:
    repo = build_history_repository(root, commits=28, files=7)
    write_file(repo, "pkg/mod00.py", "from pkg.mod01 import value\nvalue += 1\n")
    run_git(repo, "add", ".")
    run_git(
        repo,
        "commit",
        "-qm",
        f"security test {SECRET_TOKEN}",
        env=commit_env("Dave", "dave@example.com", datetime(2025, 2, 1, 10, tzinfo=UTC)),
    )
    return repo


def test_end_to_end_invariants_and_redaction(
    analysis_client: TestClient, analysis_settings: Settings
) -> None:
    repo = _build_repo(analysis_settings.clone_root / "integration-repo")
    response = analysis_client.post(
        "/api/v1/analyses", json={"source": {"kind": "local", "value": str(repo)}}
    )
    assert response.status_code == 201, response.text
    run_id = response.json()["id"]

    detail = analysis_client.get(f"/api/v1/runs/{run_id}")
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["summary"]["summary"]["commits"] == 30
    assert payload["summary"]["status"] == "succeeded"
    assert len(payload["artifacts"]) == 6

    # Deterministic risk findings are fully grounded and separate from ML output.
    assert payload["findings"]
    for finding in payload["findings"]:
        assert finding["formula_version"] == "1.0.0"
        assert finding["formula"]
        assert isinstance(finding["metrics"], dict)
        assert isinstance(finding["evidence"], list)
        assert finding["explanation"]
        assert finding["suggested_investigation"]
        assert 0.0 <= finding["score"] <= 1.0
        assert 0.0 <= finding["confidence"] <= 1.0
        assert 0.0 <= finding["evidence_completeness"] <= 1.0
        explanation = finding["grounded_explanation"]
        assert explanation["summary"]
        assert explanation["confidence_note"]
        assert explanation["grounded_in"] == [finding["id"]]

    # ML experiment honors fixed windows, purge, and honest insufficient-data reporting.
    experiment = payload["ml_experiment"]["experiment"]
    window = experiment["window"]
    assert window["gap_commits"] >= 1
    assert window["horizon_commits"] >= 1
    for fold in experiment["folds"]:
        assert fold["purge_commits"] == window["gap_commits"] + window["horizon_commits"]
        assert fold["train_rows"] > 0 and fold["test_rows"] > 0
    if experiment["status"] == "insufficient_data":
        assert experiment["predictions"] == []
        assert experiment["insufficient_reason"]
    else:
        assert experiment["status"] == "evaluated"
        assert experiment["selected_model"]
        assert experiment["held_out_metrics"] is not None
        assert experiment["baseline_held_out_metrics"] is not None
        for prediction in experiment["predictions"]:
            assert 0.0 <= prediction["probability"] <= 1.0
            assert prediction["feature_attributions"]
            assert prediction["path"] in payload["ml_experiment"]["prediction_explanations"]

    # Artifact checksums and confinement are auditable against the artifact root.
    artifact_root = analysis_settings.artifact_root.resolve()
    for artifact in payload["artifacts"]:
        stored = (artifact_root / artifact["relative_path"]).resolve()
        stored.relative_to(artifact_root)
        assert stored.is_file()
        assert hashlib.sha256(stored.read_bytes()).hexdigest() == artifact["checksum_sha256"]
        assert stored.stat().st_size == artifact["size_bytes"]

    # Committed secrets and absolute server paths never leak through API responses.
    commits = analysis_client.get(f"/api/v1/runs/{run_id}/commits")
    assert commits.status_code == 200
    assert any(redact_secrets(commit["message"]) == commit["message"] for commit in commits.json())
    assert any(SECRET_MARKER in redact_secrets(commit["message"]) for commit in commits.json())
    report = analysis_client.get(f"/api/v1/runs/{run_id}/report", params={"format": "json"})
    assert report.status_code == 200
    combined = detail.text + commits.text + report.text
    assert SECRET_TOKEN not in combined
    assert str(analysis_settings.clone_root) not in combined
    assert str(analysis_settings.artifact_root) not in combined

    # Merge flag reflects true multi-parent history, not merely having a parent.
    assert sum(commit["is_merge"] for commit in commits.json()) == 0
