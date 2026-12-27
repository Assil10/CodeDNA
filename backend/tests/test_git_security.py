"""Unit tests for untrusted repository URL and path validation."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from app.modules.git_intel.security import (
    RepositoryValidationError,
    safe_join_within,
    safe_tree_path,
    validate_clone_url,
    validate_local_repo_path,
)
from tests.git_helpers import init_repo

ALLOWED = ("github.com", "gitlab.com")


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/org/repo.git",
        "git@github.com:org/repo.git",
        "https://gitlab.com/group/sub/project",
    ],
)
def test_valid_clone_urls(url: str) -> None:
    assert validate_clone_url(url, ALLOWED) == url


@pytest.mark.parametrize(
    "url",
    [
        "file:///etc/passwd",
        "/tmp/local-repo",
        "https://evil.example/org/repo.git",
        "https://user:token@github.com/org/repo.git",
        "https://github.com/org/repo.git?token=abc",
        "https://github.com/org/../repo.git",
        "-c core.hooksPath=/tmp https://github.com/org/repo.git",
        "http://github.com/org/repo.git",
        "git@evil.example:org/repo.git",
        "https://github.com/org/repo.git\r\nmalicious",
    ],
)
def test_rejected_clone_urls(url: str) -> None:
    with pytest.raises(RepositoryValidationError):
        validate_clone_url(url, ALLOWED)


def test_local_repo_path_confined_to_root(tmp_path: Path) -> None:
    root = tmp_path / "imports"
    repo = init_repo(root / "project")
    assert validate_local_repo_path(repo, root) == repo.resolve()
    assert validate_local_repo_path("project", root) == repo.resolve()


def test_local_repo_path_rejects_escape_and_non_repos(tmp_path: Path) -> None:
    root = tmp_path / "imports"
    root.mkdir()
    outside = init_repo(tmp_path / "outside")
    (root / "plain").mkdir()

    with pytest.raises(RepositoryValidationError, match="escapes"):
        validate_local_repo_path(outside, root)
    with pytest.raises(RepositoryValidationError, match="not a Git repository"):
        validate_local_repo_path(root / "plain", root)


def test_local_repo_symlink_escape_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "imports"
    root.mkdir()
    outside = init_repo(tmp_path / "outside")
    link = root / "linked"
    try:
        os.symlink(outside, link)
    except OSError:
        # Windows without developer mode: directory junctions do not require elevation.
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(outside)],
            capture_output=True,
            check=True,
        )

    with pytest.raises(RepositoryValidationError, match="escapes"):
        validate_local_repo_path(link, root)


def test_bare_repository_is_accepted(tmp_path: Path) -> None:
    root = tmp_path / "imports"
    bare = root / "bare.git"
    bare.mkdir(parents=True)
    (bare / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
    (bare / "objects").mkdir()
    (bare / "refs").mkdir()
    assert validate_local_repo_path(bare, root) == bare.resolve()


@pytest.mark.parametrize("path", ["pkg/a.py", "dir with spaces/café.py"])
def test_safe_tree_paths(path: str) -> None:
    assert str(safe_tree_path(path)) == path


@pytest.mark.parametrize("path", ["../escape", "/absolute", "a\\b", "a\x00b", "a/./b"])
def test_unsafe_tree_paths(path: str) -> None:
    with pytest.raises(RepositoryValidationError):
        safe_tree_path(path)


def test_safe_join_within(tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    assert safe_join_within(root, "a/b.py") == root / "a" / "b.py"
    with pytest.raises(RepositoryValidationError):
        safe_join_within(root, "../outside")
