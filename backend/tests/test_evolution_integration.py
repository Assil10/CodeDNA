"""Integration tests for evolution analysis on real Git repositories."""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.modules.evolution.engine import EvolutionEngine
from app.modules.git_intel.models import RepositorySource
from app.modules.git_intel.service import GitIntelligenceService
from tests.git_helpers import build_sample_repository


def test_evolution_on_sample_repository(tmp_path: Path) -> None:
    repo_path = build_sample_repository(tmp_path / "imports")
    git_service = GitIntelligenceService(Settings(_env_file=None, clone_root=tmp_path / "imports"))
    with git_service.open_repository(
        RepositorySource(kind="local", value=str(repo_path))
    ) as repository:
        history = git_service.extract_history(repository)

    result = EvolutionEngine().analyze(history)
    assert result.summary.total_commits == 5
    assert result.summary.renames_resolved == 1
    assert result.summary.active_files == 4
    paths = {item.canonical_path for item in result.files}
    assert "pkg/new name.py" in paths
    assert "pkg/old name.py" not in paths
    assert "pkg/a.py" in paths  # deleted, still tracked historically
    deleted = next(item for item in result.files if item.canonical_path == "pkg/a.py")
    assert deleted.is_alive is False
    assert deleted.deleted_in_sha is not None
    assert result.co_changes
    assert all(0 <= edge.confidence <= 1 and 0 <= edge.jaccard <= 1 for edge in result.co_changes)

    snapshots = list(EvolutionEngine().iter_snapshots(history))
    assert len(snapshots) == 5
    assert snapshots[0].files == {}
    assert all(s.changed_in_commit for s in snapshots)
