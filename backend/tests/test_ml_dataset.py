"""Tests for fixed-window label construction and prior-only feature extraction."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.modules.evolution.models import EvolutionSnapshot, FileSnapshotStats
from app.modules.ml.dataset import FeatureExtractor, build_dataset
from app.modules.ml.models import FEATURE_NAMES, WindowSpec


def make_snapshot(
    index: int,
    files: dict[str, FileSnapshotStats],
    changed: tuple[str, ...],
) -> EvolutionSnapshot:
    return EvolutionSnapshot(
        commit_sha=f"c{index:03d}",
        commit_date=datetime(2025, 1, 1, tzinfo=UTC) + timedelta(days=index),
        files=files,
        changed_in_commit=changed,
    )


def stats(
    change_count: int,
    insertions: int,
    deletions: int,
    contributors: int = 1,
    alive: bool = True,
) -> FileSnapshotStats:
    return FileSnapshotStats(
        change_count=change_count,
        insertions=insertions,
        deletions=deletions,
        churn=insertions + deletions,
        unique_contributors=contributors,
        is_alive=alive,
    )


def sample_snapshots(n: int = 20) -> list[EvolutionSnapshot]:
    snapshots: list[EvolutionSnapshot] = []
    cumulative = {
        "hot.py": stats(0, 0, 0),
        "cold.py": stats(0, 0, 0),
    }
    for i in range(n):
        changed = ("hot.py",) if i % 2 == 0 else ()
        for path in changed:
            prev = cumulative[path]
            cumulative[path] = stats(prev.change_count + 1, prev.insertions + 3, prev.deletions + 1)
        snapshots.append(make_snapshot(i, dict(cumulative), changed))
    return snapshots


def test_label_window_uses_gap_and_horizon_only() -> None:
    window = WindowSpec(lookback_commits=3, gap_commits=1, horizon_commits=2)
    snapshots = sample_snapshots(10)
    rows, summary = build_dataset(snapshots, window)
    by_key = {(row.commit_index, row.path): row for row in rows}
    # Row at i=0: future window is [1, 3) -> commits c001, c002; hot.py changes at c002.
    assert by_key[(0, "hot.py")].label == 1
    assert by_key[(0, "cold.py")].label == 0
    # Row at i=1: future window [2, 4) -> c002, c003.
    assert by_key[(1, "hot.py")].label == 1
    # Row at i=2: future window [3, 5) -> c003, c004; hot.py changes at c004.
    assert by_key[(2, "hot.py")].label == 1
    # Commits 8, 9 have incomplete label windows with gap=1, horizon=2 (7 + 3 <= 10).
    assert max(row.commit_index for row in rows) == 7
    assert summary.excluded_trailing_rows > 0
    assert summary.warnings
    assert all(set(row.features) == set(FEATURE_NAMES) for row in rows)


def test_features_never_use_target_commit_or_future_data() -> None:
    window = WindowSpec(lookback_commits=4, gap_commits=1, horizon_commits=2)
    original = sample_snapshots(12)
    altered = [s.model_copy(deep=True) for s in original]
    # Change the future commit c005 and every later commit; earlier feature rows must not change.
    altered[5] = altered[5].model_copy(update={"changed_in_commit": ("cold.py",)})
    rows_a, _ = build_dataset(original, window)
    rows_b, _ = build_dataset(altered, window)
    keyed_a = {(row.commit_index, row.path): row for row in rows_a}
    keyed_b = {(row.commit_index, row.path): row for row in rows_b}
    for i in range(5):
        for path in ("hot.py", "cold.py"):
            assert keyed_a[(i, path)].features == keyed_b[(i, path)].features


def test_recent_features_use_bounded_lookback() -> None:
    window = WindowSpec(lookback_commits=3, gap_commits=1, horizon_commits=2)
    snapshots = sample_snapshots(12)
    rows, _ = build_dataset(snapshots, window)
    hot = [row for row in rows if row.path == "hot.py" and row.commit_index >= 3]
    # Over any 3 consecutive boundaries at most 2 hot changes occur (every other commit).
    assert all(row.features["recent_change_rate"] <= 2 / 3 for row in hot)
    assert all(row.features["log_change_count"] >= 1 for row in hot)
    assert all(row.features["days_since_first_seen"] >= 0 for row in hot)


def test_feature_extractor_head_state_matches_snapshot_sequence() -> None:
    window = WindowSpec()
    snapshots = sample_snapshots(8)
    head = make_snapshot(8, snapshots[-1].files, ())
    extractor = FeatureExtractor(window)
    for snapshot in snapshots:
        extractor.update(snapshot)
    extractor.update(head)
    vectors = extractor.vectors_for_snapshot(head)
    assert set(vectors) == {"hot.py", "cold.py"}
    assert vectors["hot.py"]["log_change_count"] > vectors["cold.py"]["log_change_count"]
    assert vectors["hot.py"]["insertions_per_change"] == 3.0
