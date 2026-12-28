"""Unit tests for rename resolution, churn, co-change, and snapshot leakage safety."""

from __future__ import annotations

from datetime import UTC, datetime

from app.modules.evolution.engine import EvolutionEngine
from app.modules.git_intel.models import (
    CommitDetail,
    CommitHistory,
    CommitInfo,
    FileChange,
    FileChangeKind,
)


def commit(
    sha: str,
    day: int,
    email: str,
    changes: list[FileChange],
    *,
    parents: tuple[str, ...] = (),
) -> CommitDetail:
    when = datetime(2025, 1, day, 12, tzinfo=UTC)
    return CommitDetail(
        commit=CommitInfo(
            sha=sha,
            parents=parents,
            author_name=email.split("@")[0],
            author_email=email,
            author_date=when,
            committer_name=email.split("@")[0],
            committer_email=email,
            committer_date=when,
            commit_date=when,
            message=f"commit {sha}",
            is_merge=bool(parents),
        ),
        changes=tuple(changes),
    )


def change(
    path: str, kind: FileChangeKind, ins: int = 1, dele: int = 0, old: str | None = None
) -> FileChange:
    return FileChange(
        path=path,
        old_path=old,
        kind=kind,
        insertions=ins,
        deletions=dele,
    )


def sample_history() -> CommitHistory:
    # Newest-first, as emitted by GitIntelligenceService.
    return CommitHistory(
        commits=(
            commit(
                "c4",
                4,
                "carol@example.com",
                [
                    change("b.py", FileChangeKind.MODIFIED, 2, 1),
                    change("c.py", FileChangeKind.ADDED, 5, 0),
                ],
                parents=("c3",),
            ),
            commit(
                "c3",
                3,
                "alice@example.com",
                [
                    change("pkg/renamed.py", FileChangeKind.RENAMED, 0, 0, old="a.py"),
                    change("b.py", FileChangeKind.MODIFIED, 1, 1),
                ],
                parents=("c2",),
            ),
            commit(
                "c2",
                2,
                "bob@example.com",
                [
                    change("a.py", FileChangeKind.MODIFIED, 3, 1),
                    change("b.py", FileChangeKind.MODIFIED, 2, 0),
                ],
                parents=("c1",),
            ),
            commit(
                "c1",
                1,
                "alice@example.com",
                [
                    change("a.py", FileChangeKind.ADDED, 4, 0),
                    change("b.py", FileChangeKind.ADDED, 3, 0),
                ],
            ),
        )
    )


def test_rename_aware_churn_and_contributors() -> None:
    result = EvolutionEngine().analyze(sample_history())
    by_path = {item.canonical_path: item for item in result.files}
    assert set(by_path) == {"pkg/renamed.py", "b.py", "c.py"}

    renamed = by_path["pkg/renamed.py"]
    assert "a.py" in renamed.aliases
    assert renamed.change_count == 3  # add + modify + rename
    assert (renamed.insertions, renamed.deletions, renamed.churn) == (7, 1, 8)
    assert renamed.created_in_sha == "c1"
    assert renamed.last_commit_sha == "c3"
    assert renamed.unique_contributors == 2
    assert renamed.contributor_emails == ("alice@example.com", "bob@example.com")
    assert renamed.is_alive is True

    assert by_path["b.py"].change_count == 4
    assert by_path["b.py"].churn == 10
    assert by_path["b.py"].unique_contributors == 3
    assert result.summary.renames_resolved == 1
    assert result.summary.total_commits == 4
    assert result.summary.active_files == 3
    assert result.summary.first_commit_date == datetime(2025, 1, 1, 12, tzinfo=UTC)


def test_co_change_metrics_and_formulas() -> None:
    result = EvolutionEngine().analyze(sample_history())
    pairs = {(edge.source, edge.target): edge for edge in result.co_changes}
    pair = pairs[("b.py", "pkg/renamed.py")]
    assert pair.co_change_count == 3  # c1, c2, c3
    assert pair.confidence == 3 / 3  # min(4, 3)
    assert pair.jaccard == 3 / 4  # union = 4 + 3 - 3
    assert pair.first_commit_sha == "c1"
    assert pair.last_commit_sha == "c3"
    assert result.summary.co_change_pairs == len(result.co_changes)


def test_deleted_file_is_marked_dead() -> None:
    history = CommitHistory(
        commits=(
            commit(
                "c2",
                2,
                "a@example.com",
                [change("gone.py", FileChangeKind.DELETED, 0, 2, old="gone.py")],
                parents=("c1",),
            ),
            commit("c1", 1, "a@example.com", [change("gone.py", FileChangeKind.ADDED, 2, 0)]),
        )
    )
    result = EvolutionEngine().analyze(history)
    gone = result.files[0]
    assert gone.is_alive is False
    assert gone.deleted_in_sha == "c2"
    assert gone.created_in_sha == "c1"
    assert result.summary.deleted_files == 1


def test_snapshots_contain_only_prior_information() -> None:
    snapshots = list(EvolutionEngine().iter_snapshots(sample_history()))
    assert len(snapshots) == 4
    assert [s.commit_sha for s in snapshots] == ["c1", "c2", "c3", "c4"]

    assert snapshots[0].files == {}
    assert snapshots[0].changed_in_commit == ("a.py", "b.py")

    assert set(snapshots[1].files) == {"a.py", "b.py"}
    assert snapshots[1].files["a.py"].change_count == 1
    assert snapshots[1].files["a.py"].churn == 4
    assert snapshots[1].changed_in_commit == ("a.py", "b.py")

    # Before c3 the rename has not happened yet; the alias is still a.py.
    assert "a.py" in snapshots[2].files
    assert "pkg/renamed.py" not in snapshots[2].files
    assert snapshots[2].files["a.py"].change_count == 2
    assert snapshots[2].changed_in_commit == ("b.py", "pkg/renamed.py")

    # Before c4 the rename is applied; c.py does not exist yet.
    assert "pkg/renamed.py" in snapshots[3].files
    assert "c.py" not in snapshots[3].files
    assert snapshots[3].files["pkg/renamed.py"].change_count == 3
    assert snapshots[3].changed_in_commit == ("b.py", "c.py")


def test_limits_and_warnings() -> None:
    truncated = sample_history().model_copy(update={"truncated": True})
    result = EvolutionEngine(max_files_per_commit=2, max_co_change_pairs=1).analyze(truncated)
    assert result.summary.warnings
    assert any("truncated" in w.lower() for w in result.summary.warnings)
    assert len(result.co_changes) <= 1


def test_equal_author_dates_respect_parent_before_child() -> None:
    # All commits share one second; SHA order (z -> a) would put the child first naively.
    z_parent = commit(
        "zparent",
        1,
        "alice@example.com",
        [change("a.py", FileChangeKind.ADDED, 2, 0)],
    )
    a_child = commit(
        "achild",
        1,
        "bob@example.com",
        [change("a.py", FileChangeKind.MODIFIED, 3, 1)],
        parents=("zparent",),
    )
    history = CommitHistory(commits=(a_child, z_parent))
    snapshots = list(EvolutionEngine().iter_snapshots(history))
    assert [s.commit_sha for s in snapshots] == ["zparent", "achild"]
    assert snapshots[0].files == {}
    assert snapshots[1].files["a.py"].change_count == 1
    assert snapshots[1].changed_in_commit == ("a.py",)


def test_empty_history() -> None:
    result = EvolutionEngine().analyze(CommitHistory())
    assert result.files == ()
    assert result.co_changes == ()
    assert result.summary.total_commits == 0
    assert result.summary.first_commit_date is None
    assert list(EvolutionEngine().iter_snapshots(CommitHistory())) == []
