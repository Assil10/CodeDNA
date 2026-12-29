"""FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.api import health, repositories, runs
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.core.redaction import redact_secrets
from app.db.session import DatabaseSession
from app.modules.git_intel.security import RepositoryValidationError

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a configured application instance (tests pass isolated settings)."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    database = DatabaseSession(cfg)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        # SQLite is used for hermetic local/test execution; PostgreSQL uses Alembic migrations.
        if cfg.database_url.startswith("sqlite"):
            database.create_schema()
        logger.info(
            "application_startup",
            extra={"environment": cfg.environment, "version": __version__},
        )
        yield
        database.engine.dispose()
        logger.info("application_shutdown")

    application = FastAPI(
        title=cfg.app_name,
        description="Repository Intelligence and Architectural Evolution Prediction Platform",
        version=__version__,
        lifespan=lifespan,
    )
    application.state.settings = cfg
    application.state.database = database
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @application.exception_handler(RepositoryValidationError)
    async def validation_error_handler(
        request: Request, exc: RepositoryValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=400,
            content={"detail": redact_secrets(str(exc))},
        )

    application.include_router(health.router, prefix=cfg.api_prefix)
    application.include_router(repositories.router, prefix=cfg.api_prefix)
    application.include_router(runs.router, prefix=cfg.api_prefix)
    return application


app = create_app()
