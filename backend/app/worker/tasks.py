"""Background analysis task executed by Celery workers."""

from __future__ import annotations

import logging

from celery import Task

from app.core.config import Settings
from app.db.session import DatabaseSession
from app.services.analysis_service import AnalysisService
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(bind=True, name="codena.run_analysis")  # type: ignore[untyped-decorator]
def run_analysis_task(self: Task, run_id: str) -> dict[str, object]:
    """Run a persisted analysis and return its final status summary."""
    settings = Settings(_env_file=None)
    database = DatabaseSession(settings)
    service = AnalysisService(settings, database)
    logger.info(
        "celery_analysis_started",
        extra={"analysis_run_id": run_id, "task_id": self.request.id},
    )
    run = service.run_analysis(run_id)
    logger.info(
        "celery_analysis_finished",
        extra={
            "analysis_run_id": run_id,
            "task_id": self.request.id,
            "status": run.status,
        },
    )
    return {
        "run_id": run.id,
        "repository_id": run.repository_id,
        "status": run.status,
        "commit_sha": run.commit_sha,
        "task_id": self.request.id,
    }
