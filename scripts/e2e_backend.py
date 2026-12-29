"""Real backend server for Playwright end-to-end integration tests.

Creates an isolated temporary SQLite database, artifact/clone roots, and a genuine
multi-commit Git repository inside the clone root. No API responses are mocked.
"""

from __future__ import annotations

import os
import shutil
import stat
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND = ROOT / "backend"
sys.path.insert(0, str(BACKEND))

import uvicorn  # noqa: E402

from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from tests.git_helpers import build_history_repository  # noqa: E402

E2E_ROOT = Path(tempfile.gettempdir()) / "codena-e2e-stack"
FIXTURE_NAME = "e2e-sample"


def _remove_readonly(func: object, path: str, _exc: object) -> None:
    """Git marks loose object files read-only on Windows; clear the flag and retry."""
    os.chmod(path, stat.S_IWRITE)
    if callable(func):
        func(path)


def main() -> None:
    if E2E_ROOT.exists():
        shutil.rmtree(E2E_ROOT, onexc=_remove_readonly)
    clone_root = E2E_ROOT / "imports"
    clone_root.mkdir(parents=True)
    build_history_repository(clone_root / FIXTURE_NAME, commits=28, files=7)

    settings = Settings(
        _env_file=None,
        environment="test",
        log_level="WARNING",
        database_url=f"sqlite:///{E2E_ROOT / 'codena.db'}",
        artifact_root=E2E_ROOT / "artifacts",
        clone_root=clone_root,
        analysis_mode="sync",
        allowed_clone_hosts=("github.com",),
        cors_origins=("http://127.0.0.1:4173",),
    )
    uvicorn.run(create_app(settings), host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
