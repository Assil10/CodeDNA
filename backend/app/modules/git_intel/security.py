"""Validation and path-confinement for untrusted repository sources."""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse


class RepositoryValidationError(ValueError):
    """Raised when a repository URL or local path fails safety validation."""


_FORBIDDEN_URL_CHARS = frozenset("\x00\r\n\t")


def validate_clone_url(url: str, allowed_hosts: tuple[str, ...] | list[str] | set[str]) -> str:
    """Validate a remote clone URL against scheme, credential, and host allow-lists.

    Only `https://...` and `git@host:path` forms are accepted. Local paths,
    `file://` URLs, embedded credentials, option injection, and non-allow-listed
    hosts are rejected.
    """
    candidate = url.strip()
    if (
        not candidate
        or candidate.startswith("-")
        or any(c in _FORBIDDEN_URL_CHARS for c in candidate)
    ):
        raise RepositoryValidationError("Invalid clone URL")

    host: str | None = None
    repo_path: str

    if candidate.startswith("https://"):
        parsed = urlparse(candidate)
        if parsed.username or parsed.password:
            raise RepositoryValidationError("Credentials in clone URLs are not allowed")
        if parsed.query or parsed.fragment:
            raise RepositoryValidationError("Query strings and fragments are not allowed")
        host = parsed.hostname
        repo_path = parsed.path
    elif "://" not in candidate and "@" in candidate and ":" in candidate:
        user_host, _, repo_path = candidate.partition(":")
        user, at, host = user_host.rpartition("@")
        if not at or user != "git":
            raise RepositoryValidationError("Only git@host:path SSH URLs are supported")
    else:
        raise RepositoryValidationError("Only https:// and git@host:path clone URLs are supported")

    if not host or host.lower() not in {h.lower() for h in allowed_hosts}:
        raise RepositoryValidationError("Clone host is not in the allow-list")

    parts = PurePosixPath(repo_path).parts
    if not parts or any(part in ("..", ".") for part in parts) or repo_path.startswith("-"):
        raise RepositoryValidationError("Invalid repository path in clone URL")

    return candidate


def is_git_repository_dir(path: Path) -> bool:
    """Return True for working trees and bare Git repositories."""
    if (path / ".git").exists():
        return True
    return (path / "HEAD").is_file() and (path / "objects").is_dir() and (path / "refs").is_dir()


def validate_local_repo_path(path: str | Path, allowed_root: str | Path) -> Path:
    """Resolve a local repository path and confine it inside `allowed_root`.

    Symlinks are resolved before containment checks, preventing traversal outside
    the configured import root.
    """
    root = Path(allowed_root).expanduser().resolve()
    candidate = Path(path).expanduser()
    resolved = candidate.resolve() if candidate.is_absolute() else (root / candidate).resolve()

    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise RepositoryValidationError("Repository path escapes the allowed import root") from exc

    if not is_git_repository_dir(resolved):
        raise RepositoryValidationError("Path is not a Git repository")
    return resolved


def safe_tree_path(path: str) -> PurePosixPath:
    """Validate a path relative to a Git tree (never a filesystem path)."""
    if not path or "\x00" in path or "\\" in path or path.startswith("/"):
        raise RepositoryValidationError("Invalid repository-relative path")
    raw_parts = path.split("/")
    if any(part in ("..", ".") for part in raw_parts):
        raise RepositoryValidationError("Repository-relative path contains traversal")
    return PurePosixPath(path)


def safe_join_within(root: Path, relative: str | Path) -> Path:
    """Join a relative path to `root` and enforce containment after symlink resolution."""
    resolved_root = root.resolve()
    candidate = (resolved_root / relative).resolve()
    try:
        candidate.relative_to(resolved_root)
    except ValueError as exc:
        raise RepositoryValidationError("Resolved path escapes the workspace") from exc
    return candidate


def decode_git_bytes(raw: bytes) -> str:
    """Decode Git output losslessly for filesystem paths."""
    return os.fsdecode(raw)
