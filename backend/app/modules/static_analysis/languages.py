"""Language detection and canonical module naming."""

from __future__ import annotations

from pathlib import PurePosixPath

from app.modules.static_analysis.models import Language

SUPPORTED_EXTENSIONS: dict[str, Language] = {
    ".py": Language.PYTHON,
    ".js": Language.JAVASCRIPT,
    ".jsx": Language.JAVASCRIPT,
    ".mjs": Language.JAVASCRIPT,
    ".cjs": Language.JAVASCRIPT,
    ".ts": Language.TYPESCRIPT,
    ".tsx": Language.TYPESCRIPT,
    ".mts": Language.TYPESCRIPT,
    ".cts": Language.TYPESCRIPT,
}


def normalize_path(path: str) -> str:
    """Normalize a repository-relative path to POSIX separators without leading ./."""
    normalized = path.replace("\\", "/")
    while normalized.startswith("./"):
        normalized = normalized[2:]
    return normalized


def detect_language(path: str) -> Language | None:
    return SUPPORTED_EXTENSIONS.get(PurePosixPath(normalize_path(path)).suffix.lower())


def module_key(path: str) -> str:
    """Return a stable module identifier from a repository-relative path.

    Example: `pkg/auth.py` -> `pkg.auth`, `src/lib/api.ts` -> `src.lib.api`.
    """
    normalized = normalize_path(path)
    stem = PurePosixPath(normalized).with_suffix("")
    return ".".join(part for part in stem.parts if part not in ("", "."))
