"""FastAPI application factory and ASGI entrypoint."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api import health
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build a configured application instance (tests pass isolated settings)."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "application_startup",
            extra={"environment": cfg.environment, "version": __version__},
        )
        yield
        logger.info("application_shutdown")

    application = FastAPI(
        title=cfg.app_name,
        description="Repository Intelligence and Architectural Evolution Prediction Platform",
        version=__version__,
        lifespan=lifespan,
    )
    application.state.settings = cfg
    application.add_middleware(
        CORSMiddleware,
        allow_origins=list(cfg.cors_origins),
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )
    application.include_router(health.router, prefix=cfg.api_prefix)
    return application


app = create_app()
