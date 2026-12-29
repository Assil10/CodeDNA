"""End-to-end analysis orchestration and persistence tests."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from app.core.config import Settings
from app.db.models import (
    AnalysisRunRow,
    ArtifactRow,
    CoChangeRow,
    CommitRow,
    FileMetricRow,
    MlExperimentRow,
    RepositoryRow,
    RiskFindingRow,
)
from app.db.session import DatabaseSession
from app.modules.git_intel.models import RepositorySource
from app.services.analysis_service import AnalysisService
from app.services.artifact_store import ArtifactRecord, ArtifactStore
from tests.git_helpers import build_history_repository


def _setup(tmp_path: Path) -> tuple[Settings, DatabaseSession, Path]:
    settings = Settings(
        _env_file=None,
        environment="test",
        log_level="WARNING",
        database_url=f"sqlite:///{tmp_path / 'codena.db'}",
        artifact_root=tmp_path / "artifacts",
        clone_root=tmp_path / "imports",
        analysis_mode="sync",
    )
    database = DatabaseSession(settings)
    database.create_schema()
    repo_path = build_history_repository(settings.clone_root / "history-repo", commits=28, files=7)
    return settings, database, repo_path


def test_full_pipeline_persists_normalized_rows_and_artifacts(tmp_path: Path) -> None:
    settings, database, repo_path = _setup(tmp_path)
    service = AnalysisService(settings, database)
    run = service.start_analysis(
        RepositorySource(kind="local", value=str(repo_path)),
    )
    assert run.status == "succeeded"
    assert run.error_message is None
    assert run.commit_sha is not None
    assert run.summary["commits"] == 29
    assert run.summary["findings"] >= 0
    assert run.summary["artifacts"] == 6

    with database.session() as db:
        assert len(db.scalars(select(RepositoryRow)).all()) == 1
        assert db.scalars(select(RepositoryRow)).one().name == "history-repo"
        assert len(db.scalars(select(CommitRow)).all()) == 29
        assert len(db.scalars(select(FileMetricRow)).all()) >= 7
        assert len(db.scalars(select(CoChangeRow)).all()) > 0
        assert len(db.scalars(select(RiskFindingRow)).all()) > 0
        experiment = db.scalars(select(MlExperimentRow)).one()
        assert experiment.status in ("evaluated", "insufficient_data")
        artifacts = db.scalars(select(ArtifactRow)).all()
        assert {row.kind for row in artifacts} == {
            "file_graph",
            "package_graph",
            "file_graph_cytoscape",
            "package_graph_cytoscape",
            "report_json",
            "report_pdf",
        }

    store = ArtifactStore(settings)
    artifact_by_kind = {row.kind: row for row in artifacts}

    def record(kind: str) -> ArtifactRecord:
        row = artifact_by_kind[kind]
        return ArtifactRecord(
            kind=row.kind,
            relative_path=row.relative_path,
            checksum_sha256=row.checksum_sha256,
            size_bytes=row.size_bytes,
            media_type=row.media_type,
        )

    assert store.read_bytes(record("report_pdf")).startswith(b"%PDF-")
    graph = store.read_json(record("file_graph"))
    assert graph["aggregation"] == "file"
    cytoscape = store.read_json(record("file_graph_cytoscape"))
    assert isinstance(cytoscape["elements"], list)

    # Re-running the same repository reuses commit rows and produces a distinct run.
    second = service.start_analysis(RepositorySource(kind="local", value=str(repo_path)))
    assert second.status == "succeeded"
    assert second.id != run.id
    with database.session() as db:
        assert len(db.scalars(select(CommitRow)).all()) == 29
        assert len(db.scalars(select(AnalysisRunRow)).all()) == 2


def test_celery_dispatch_records_queued_run_and_worker_executes(
    tmp_path: Path, monkeypatch: object
) -> None:
    settings, database, repo_path = _setup(tmp_path)
    settings = settings.model_copy(update={"analysis_mode": "celery"})
    service = AnalysisService(settings, database)
    from app.worker.tasks import run_analysis_task

    dispatched: list[str] = []
    monkeypatch.setattr(run_analysis_task, "delay", lambda run_id: dispatched.append(run_id))
    queued = service.start_analysis(RepositorySource(kind="local", value=str(repo_path)))
    assert queued.status == "queued"
    assert dispatched == [queued.id]

    executed = service.run_analysis(queued.id)
    assert executed.status == "succeeded"


def test_pipeline_failure_is_persisted_with_redacted_message(
    tmp_path: Path, monkeypatch: object
) -> None:
    settings, database, repo_path = _setup(tmp_path)
    service = AnalysisService(settings, database)
    run = service.start_analysis(RepositorySource(kind="local", value=str(repo_path)))
    monkeypatch.setattr(
        service._git,
        "extract_history",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            RuntimeError("failed with api_key=supersecretvalue123")
        ),
    )
    finished = service.run_analysis(run.id)
    assert finished.status == "failed"
    assert finished.error_message is not None
    assert "supersecretvalue123" not in finished.error_message
    assert "[REDACTED]" in finished.error_message
