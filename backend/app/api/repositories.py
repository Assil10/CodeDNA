"""Repository registration and analysis initiation endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select

from app.api.deps import DatabaseDep, SettingsDep, require_auth
from app.api.schemas import (
    AnalysisRequest,
    AnalysisRerunRequest,
    RepositoryRead,
    RunSummaryRead,
)
from app.core.config import Settings
from app.db.models import AnalysisRunRow, RepositoryRow
from app.db.session import DatabaseSession
from app.modules.git_intel.models import RepositorySource
from app.services.analysis_service import AnalysisService

router = APIRouter(tags=["repositories"], dependencies=[Depends(require_auth)])


def _service(database: DatabaseSession, settings: Settings) -> AnalysisService:
    return AnalysisService(settings, database)


@router.get("/repositories", response_model=list[RepositoryRead])
def list_repositories(
    database: DatabaseDep,
) -> list[RepositoryRead]:
    with database.session() as db:
        repos = db.scalars(select(RepositoryRow).order_by(RepositoryRow.created_at.desc())).all()
        runs = db.scalars(select(AnalysisRunRow).order_by(AnalysisRunRow.created_at.desc())).all()
    latest: dict[str, AnalysisRunRow] = {}
    for run in runs:
        latest.setdefault(run.repository_id, run)
    return [
        RepositoryRead.from_row(
            repo,
            latest_run_id=latest[repo.id].id if repo.id in latest else None,
            latest_run_status=latest[repo.id].status if repo.id in latest else None,
        )
        for repo in repos
    ]


@router.get("/repositories/{repository_id}", response_model=RepositoryRead)
def get_repository(repository_id: str, database: DatabaseDep) -> RepositoryRead:
    with database.session() as db:
        repo = db.get(RepositoryRow, repository_id)
        if repo is None:
            raise HTTPException(status_code=404, detail="Repository not found")
        run = db.scalar(
            select(AnalysisRunRow)
            .where(AnalysisRunRow.repository_id == repository_id)
            .order_by(AnalysisRunRow.created_at.desc())
        )
    return RepositoryRead.from_row(
        repo,
        latest_run_id=run.id if run else None,
        latest_run_status=run.status if run else None,
    )


@router.post("/analyses", response_model=RunSummaryRead)
def start_analysis(
    payload: AnalysisRequest,
    database: DatabaseDep,
    settings: SettingsDep,
    response: Response,
) -> RunSummaryRead:
    """Start a new analysis; 202 when queued on Celery, 201 when completed inline."""
    service = _service(database, settings)
    try:
        run = service.start_analysis(payload.source, branch=payload.branch)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result = RunSummaryRead.from_row(run)
    response.status_code = (
        status.HTTP_202_ACCEPTED if result.status == "queued" else status.HTTP_201_CREATED
    )
    return result


@router.post("/repositories/{repository_id}/analyses", response_model=RunSummaryRead)
def rerun_analysis(
    repository_id: str,
    database: DatabaseDep,
    settings: SettingsDep,
    response: Response,
    payload: AnalysisRerunRequest | None = None,
) -> RunSummaryRead:
    """Re-run analysis for an existing repository, pinning its previously seen commit."""
    with database.session() as db:
        repo = db.get(RepositoryRow, repository_id)
        if repo is None:
            raise HTTPException(status_code=404, detail="Repository not found")
        source = {"kind": repo.source_kind, "value": repo.source_value}
    service = _service(database, settings)
    try:
        run = service.start_analysis(
            RepositorySource.model_validate(source),
            branch=payload.branch if payload else None,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    result = RunSummaryRead.from_row(run)
    response.status_code = (
        status.HTTP_202_ACCEPTED if result.status == "queued" else status.HTTP_201_CREATED
    )
    return result
