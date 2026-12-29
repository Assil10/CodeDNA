"""Normalized SQLAlchemy schema and cascade behavior tests."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy import select

from app.core.config import Settings
from app.db.models import (
    AnalysisRunRow,
    ArtifactRow,
    CommitRow,
    FileChangeRow,
    FileMetricRow,
    MlExperimentRow,
    RepositoryRow,
    RiskFindingRow,
)
from app.db.session import DatabaseSession


def test_schema_relationships_and_cascade(tmp_path: Path) -> None:
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'schema.db'}",
        artifact_root=tmp_path / "artifacts",
        clone_root=tmp_path / "repos",
    )
    database = DatabaseSession(settings)
    database.create_schema()
    repo_id, run_id = str(uuid4()), str(uuid4())
    with database.session() as db:
        repo = RepositoryRow(
            id=repo_id,
            name="sample",
            source_kind="local",
            source_value="/hidden/path",
        )
        commit = CommitRow(
            id=str(uuid4()),
            repository_id=repo_id,
            sha="a" * 40,
            parents=[],
            author_name="Alice",
            author_email="alice@example.com",
            author_date=datetime(2025, 1, 1, tzinfo=UTC),
            committer_name="Alice",
            committer_email="alice@example.com",
            committer_date=datetime(2025, 1, 1, tzinfo=UTC),
            message="initial",
        )
        commit.changes.append(
            FileChangeRow(
                id=str(uuid4()),
                path="pkg/a.py",
                kind="added",
                insertions=4,
                deletions=0,
            )
        )
        repo.commits.append(commit)
        run = AnalysisRunRow(id=run_id, repository_id=repo_id, status="succeeded", summary={})
        run.file_metrics.append(
            FileMetricRow(id=str(uuid4()), path="pkg/a.py", churn=4, fan_in=0, fan_out=0)
        )
        run.risk_findings.append(
            RiskFindingRow(
                id=str(uuid4()),
                finding_id="1.0.0:hotspot:pkg/a.py",
                category="hotspot",
                severity="medium",
                target="pkg/a.py",
                score=0.6,
                formula_version="1.0.0",
                formula="x",
                explanation="because",
                suggested_investigation="inspect",
                confidence=0.8,
                evidence_completeness=0.7,
            )
        )
        run.ml_experiment = MlExperimentRow(
            id=str(uuid4()), analysis_run_id=run_id, status="insufficient_data", ml_version="1.0.0"
        )
        run.artifacts.append(
            ArtifactRow(
                id=str(uuid4()),
                analysis_run_id=run_id,
                kind="report_json",
                relative_path=f"{run_id}/report_json.json",
                checksum_sha256="0" * 64,
                size_bytes=2,
                media_type="application/json",
            )
        )
        repo.runs.append(run)
        db.add(repo)

    with database.session() as db:
        assert db.scalars(select(CommitRow)).all()
        assert db.scalars(select(FileChangeRow)).all()
        assert db.get(AnalysisRunRow, run_id) is not None
        assert db.scalars(select(MlExperimentRow)).all()
        db.delete(db.get(RepositoryRow, repo_id))
    with database.session() as db:
        assert db.scalars(select(AnalysisRunRow)).all() == []
        assert db.scalars(select(CommitRow)).all() == []
        assert db.scalars(select(FileChangeRow)).all() == []
        assert db.scalars(select(FileMetricRow)).all() == []
        assert db.scalars(select(RiskFindingRow)).all() == []
        assert db.scalars(select(MlExperimentRow)).all() == []
        assert db.scalars(select(ArtifactRow)).all() == []
