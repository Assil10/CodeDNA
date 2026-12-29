"""Run inspection, graph, report, findings, and prediction endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.api.deps import DatabaseDep, SettingsDep, require_auth
from app.api.schemas import (
    CommitRead,
    ExperimentRead,
    FindingRead,
    RunDetailRead,
    RunSummaryRead,
    artifact_read,
    co_change_read,
    file_metric_read,
)
from app.core.config import Settings
from app.db.models import (
    AnalysisRunRow,
    ArtifactRow,
    CoChangeRow,
    CommitRow,
    FileMetricRow,
    MlExperimentRow,
    RiskFindingRow,
)
from app.services.artifact_store import ArtifactRecord, ArtifactStore

router = APIRouter(tags=["runs"], dependencies=[Depends(require_auth)])


def _load_run(database: DatabaseDep, run_id: str) -> AnalysisRunRow:
    with database.session() as db:
        row = db.get(AnalysisRunRow, run_id)
        if row is None:
            raise HTTPException(status_code=404, detail="Analysis run not found")
        return row


def _read_artifact(settings: Settings, database: DatabaseDep, run_id: str, kind: str) -> bytes:
    with database.session() as db:
        row = db.scalar(
            select(ArtifactRow).where(
                ArtifactRow.analysis_run_id == run_id,
                ArtifactRow.kind == kind,
            )
        )
        if row is None:
            raise HTTPException(status_code=404, detail=f"Artifact '{kind}' not found")
        record = ArtifactRecord(
            kind=row.kind,
            relative_path=row.relative_path,
            checksum_sha256=row.checksum_sha256,
            size_bytes=row.size_bytes,
            media_type=row.media_type,
        )
    try:
        return ArtifactStore(settings).read_bytes(record)
    except (OSError, ValueError) as exc:
        raise HTTPException(
            status_code=409, detail="Stored artifact failed integrity check"
        ) from exc


@router.get("/runs", response_model=list[RunSummaryRead])
def list_runs(
    database: DatabaseDep, limit: int = Query(default=50, ge=1, le=200)
) -> list[RunSummaryRead]:
    with database.session() as db:
        rows = db.scalars(
            select(AnalysisRunRow).order_by(AnalysisRunRow.created_at.desc()).limit(limit)
        ).all()
    return [RunSummaryRead.from_row(row) for row in rows]


@router.get("/runs/{run_id}", response_model=RunDetailRead)
def get_run(run_id: str, database: DatabaseDep) -> RunDetailRead:
    row = _load_run(database, run_id)
    with database.session() as db:
        metrics = db.scalars(
            select(FileMetricRow)
            .where(FileMetricRow.analysis_run_id == run_id)
            .order_by(FileMetricRow.churn.desc(), FileMetricRow.path)
        ).all()
        co_changes = db.scalars(
            select(CoChangeRow)
            .where(CoChangeRow.analysis_run_id == run_id)
            .order_by(CoChangeRow.co_change_count.desc(), CoChangeRow.source)
        ).all()
        findings = db.scalars(
            select(RiskFindingRow)
            .where(RiskFindingRow.analysis_run_id == run_id)
            .order_by(RiskFindingRow.score.desc(), RiskFindingRow.target)
        ).all()
        experiment = db.scalar(
            select(MlExperimentRow)
            .options(selectinload(MlExperimentRow.predictions))
            .where(MlExperimentRow.analysis_run_id == run_id)
        )
        artifacts = db.scalars(
            select(ArtifactRow)
            .where(ArtifactRow.analysis_run_id == run_id)
            .order_by(ArtifactRow.kind)
        ).all()
    return RunDetailRead(
        summary=RunSummaryRead.from_row(row),
        file_metrics=tuple(file_metric_read(m) for m in metrics),
        co_changes=tuple(co_change_read(c) for c in co_changes),
        findings=tuple(FindingRead.from_row(f) for f in findings),
        ml_experiment=ExperimentRead.from_row(experiment),
        artifacts=tuple(artifact_read(a) for a in artifacts),
    )


@router.get("/runs/{run_id}/commits", response_model=list[CommitRead])
def get_commits(
    run_id: str,
    database: DatabaseDep,
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
) -> list[CommitRead]:
    run = _load_run(database, run_id)
    with database.session() as db:
        rows = db.scalars(
            select(CommitRow)
            .options(selectinload(CommitRow.changes))
            .where(CommitRow.repository_id == run.repository_id)
            .order_by(CommitRow.author_date.desc(), CommitRow.sha.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    return [CommitRead.from_row(row) for row in rows]


@router.get("/runs/{run_id}/findings", response_model=list[FindingRead])
def get_findings(
    run_id: str,
    database: DatabaseDep,
    severity: str | None = None,
    category: str | None = None,
) -> list[FindingRead]:
    _load_run(database, run_id)
    with database.session() as db:
        query = select(RiskFindingRow).where(RiskFindingRow.analysis_run_id == run_id)
        if severity:
            query = query.where(RiskFindingRow.severity == severity)
        if category:
            query = query.where(RiskFindingRow.category == category)
        rows = db.scalars(query.order_by(RiskFindingRow.score.desc(), RiskFindingRow.target)).all()
    return [FindingRead.from_row(row) for row in rows]


@router.get("/runs/{run_id}/predictions", response_model=ExperimentRead | None)
def get_predictions(run_id: str, database: DatabaseDep) -> ExperimentRead | None:
    _load_run(database, run_id)
    with database.session() as db:
        experiment = db.scalar(
            select(MlExperimentRow)
            .options(selectinload(MlExperimentRow.predictions))
            .where(MlExperimentRow.analysis_run_id == run_id)
        )
    return ExperimentRead.from_row(experiment)


@router.get("/runs/{run_id}/graph")
def get_graph(
    run_id: str,
    database: DatabaseDep,
    settings: SettingsDep,
    level: Literal["file", "package"] = "file",
    format: Literal["typed", "cytoscape"] = "typed",
) -> Response:
    _load_run(database, run_id)
    suffix = "_cytoscape" if format == "cytoscape" else ""
    payload = _read_artifact(settings, database, run_id, f"{level}_graph{suffix}")
    return Response(content=payload, media_type="application/json")


@router.get("/runs/{run_id}/report")
def get_report(
    run_id: str,
    database: DatabaseDep,
    settings: SettingsDep,
    format: Literal["json", "pdf"] = "json",
) -> Response:
    _load_run(database, run_id)
    payload = _read_artifact(settings, database, run_id, f"report_{format}")
    if format == "pdf":
        return Response(
            content=payload,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f'attachment; filename="codena-report-{run_id[:8]}.pdf"'
            },
        )
    return Response(content=payload, media_type="application/json")
