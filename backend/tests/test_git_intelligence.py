"""Integration tests for Git Intelligence against real local Git repositories."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.core.config import Settings
from app.modules.git_intel.git_repository import RepositoryAnalysisError
from app.modules.git_intel.models import FileChangeKind, RepositorySource
from app.modules.git_intel.security import RepositoryValidationError
from app.modules.git_intel.service import GitIntelligenceService
from tests.git_helpers import build_sample_repository, init_repo, run_git, run_git_in, write_file


@pytest.fixture()
def sample_repo(tmp_path: Path) -> Path:
    return build_sample_repository(tmp_path / "imports")


@pytest.fixture()
def service(tmp_path: Path) -> GitIntelligenceService:
    return GitIntelligenceService(Settings(_env_file=None, clone_root=tmp_path / "imports"))


def test_inspect_branches_and_head(sample_repo: Path, service: GitIntelligenceService) -> None:
    with service.open_repository(RepositorySource(kind="local", value=str(sample_repo))) as repo:
        inspection = service.inspect(repo)
        assert inspection.head_sha is not None
        assert inspection.commit_count == 5
        assert inspection.is_shallow is False
        assert inspection.default_branch == "main"
        names = {branch.name for branch in inspection.branches}
        assert {"main", "feature"} <= names
        assert any(branch.is_default for branch in inspection.branches if branch.name == "main")


def test_extract_history_captures_changes_renames_and_merges(
    sample_repo: Path, service: GitIntelligenceService
) -> None:
    with service.open_repository(RepositorySource(kind="local", value=str(sample_repo))) as repo:
        history = service.extract_history(repo)
        assert len(history.commits) == 5
        assert history.truncated is False
        assert history.commits[-1].commit.message == "initial commit"
        assert history.commits[-1].commit.parents == ()
        assert any(
            c.commit.is_merge and c.commit.message == "merge feature" for c in history.commits
        )
        assert sum(c.commit.is_merge for c in history.commits) == 1
        assert all(
            not c.commit.is_merge for c in history.commits if c.commit.message != "merge feature"
        )

        rename_commit = next(c for c in history.commits if c.commit.message == "modify and rename")
        by_path = {change.path: change for change in rename_commit.changes}
        assert "pkg/new name.py" in by_path
        assert by_path["pkg/new name.py"].kind == FileChangeKind.RENAMED
        assert by_path["pkg/new name.py"].old_path == "pkg/old name.py"
        assert by_path["pkg/café.py"].path == "pkg/café.py"
        assert by_path["pkg/a.py"].deletions == 1

        binary_commit = next(
            c for c in history.commits if c.commit.message == "delete and add binary"
        )
        changes = {c.path: c for c in binary_commit.changes}
        assert changes["pkg/a.py"].kind == FileChangeKind.DELETED
        assert changes["assets/blob.bin"].is_binary is True


def test_historical_tree_listing_and_blob_reading(
    sample_repo: Path, service: GitIntelligenceService
) -> None:
    with service.open_repository(RepositorySource(kind="local", value=str(sample_repo))) as repo:
        history = service.extract_history(repo)
        initial = history.commits[-1].commit.sha
        rename = next(
            c.commit.sha for c in history.commits if c.commit.message == "modify and rename"
        )

        initial_files = repo.list_files(initial)
        assert "pkg/old name.py" in initial_files.entries
        assert "pkg/new name.py" not in initial_files.entries
        assert "print('café')" in (repo.read_text(rename, "pkg/café.py") or "")
        assert repo.read_text(rename, "assets/blob.bin") is None
        assert repo.read_text(rename, "pkg/does-not-exist.py") is None


def test_contributors_frequency_and_incremental_extraction(
    sample_repo: Path, service: GitIntelligenceService
) -> None:
    with service.open_repository(RepositorySource(kind="local", value=str(sample_repo))) as repo:
        history = service.extract_history(repo)
        contributors = service.contributors(history)
        assert len(contributors) == 3
        assert contributors[0].email == "alice@example.com"
        assert contributors[0].commit_count == 2
        assert service.commit_frequency(history, "month") == {"2025-01": 5}

        changes = service.change_frequency(history)
        assert changes["pkg/new name.py"] >= 1

        known = {c.commit.sha for c in history.commits[2:]}
        incremental = service.incremental_history(repo, known)
        assert len(incremental.commits) == 2
        assert {c.commit.sha for c in incremental.commits}.isdisjoint(known)


def test_max_commits_limit_sets_truncated(sample_repo: Path, tmp_path: Path) -> None:
    service = GitIntelligenceService(
        Settings(_env_file=None, clone_root=tmp_path / "imports", max_commits_per_analysis=2)
    )
    with service.open_repository(RepositorySource(kind="local", value=str(sample_repo))) as repo:
        history = service.extract_history(repo)
        assert len(history.commits) == 2
        assert history.truncated is True


def test_shallow_repository_is_handled_gracefully(
    sample_repo: Path, tmp_path: Path, service: GitIntelligenceService
) -> None:
    shallow = tmp_path / "imports" / "shallow"
    shallow.parent.mkdir(parents=True, exist_ok=True)
    run_git_in(
        shallow.parent,
        "clone",
        "-q",
        "--depth=2",
        f"file://{sample_repo.as_posix()}",
        str(shallow),
    )

    with service.open_repository(RepositorySource(kind="local", value=str(shallow))) as repo:
        inspection = service.inspect(repo)
        assert inspection.is_shallow is True
        assert any("shallow" in warning.lower() for warning in inspection.warnings)
        history = service.extract_history(repo)
        # A shallow clone at a merge commit includes both boundary parents.
        assert 2 <= len(history.commits) < 5
        assert any("shallow" in warning.lower() for warning in history.warnings)


def test_empty_repository_and_invalid_path(tmp_path: Path, service: GitIntelligenceService) -> None:
    empty = init_repo(tmp_path / "imports" / "empty")
    with service.open_repository(RepositorySource(kind="local", value=str(empty))) as repo:
        inspection = service.inspect(repo)
        assert inspection.head_sha is None
        assert inspection.commit_count == 0
        assert inspection.warnings
        assert service.extract_history(repo).commits == ()

    with pytest.raises(RepositoryValidationError):
        service.open_repository(RepositorySource(kind="local", value=str(tmp_path / "missing")))


def test_remote_clone_rejects_untrusted_host(service: GitIntelligenceService) -> None:
    with pytest.raises(RepositoryValidationError):
        service.open_repository(
            RepositorySource(kind="remote", value="https://evil.example/org/repo.git")
        )


def test_local_import_rejects_path_outside_root(
    tmp_path: Path, service: GitIntelligenceService
) -> None:
    outside = init_repo(tmp_path / "outside")
    with pytest.raises(RepositoryValidationError):
        service.open_repository(RepositorySource(kind="local", value=str(outside)))


def test_read_size_limit(tmp_path: Path, service: GitIntelligenceService) -> None:
    repo_path = init_repo(tmp_path / "imports" / "large")
    write_file(repo_path, "big.txt", "a" * 100)
    run_git(repo_path, "add", ".")
    run_git(repo_path, "commit", "-qm", "add large")
    with service.open_repository(RepositorySource(kind="local", value=str(repo_path))) as repo:
        sha = service.extract_history(repo).commits[0].commit.sha
        with pytest.raises(RepositoryAnalysisError):
            repo.read_text(sha, "big.txt", max_bytes=10)
