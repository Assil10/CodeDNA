"""Database engine and session factory with SQLite support for hermetic tests."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from fastapi import Request
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.db import models as _models  # noqa: F401  (register tables on Base.metadata)
from app.db.base import Base


def build_engine(settings: Settings) -> Engine:
    url = settings.database_url
    if url.startswith("sqlite"):
        return create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool if ":memory:" in url else None,
            future=True,
        )
    return create_engine(url, pool_pre_ping=True, future=True)


class DatabaseSession:
    """Owns an SQLAlchemy engine and produces short-lived transactional sessions."""

    def __init__(self, settings: Settings) -> None:
        self.engine = build_engine(settings)
        self.session_factory = sessionmaker(
            bind=self.engine, autoflush=False, autocommit=False, expire_on_commit=False
        )

    def create_schema(self) -> None:
        Base.metadata.create_all(self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        db = self.session_factory()
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()


def get_database(request: Request) -> DatabaseSession:
    """FastAPI dependency returning the instance-scoped database session manager."""
    database: DatabaseSession = request.app.state.database
    return database
