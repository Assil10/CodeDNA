"""Celery application configured from validated CodeDNA settings."""

from __future__ import annotations

from celery import Celery

from app.core.config import Settings

settings = Settings(_env_file=None)

celery_app = Celery(
    "codena",
    broker=settings.broker_url,
    backend=settings.result_backend_url,
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    worker_prefetch_multiplier=1,
    task_acks_late=True,
)
