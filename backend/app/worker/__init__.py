"""Celery worker application and background analysis tasks."""

from app.worker.celery_app import celery_app

__all__ = ["celery_app"]
