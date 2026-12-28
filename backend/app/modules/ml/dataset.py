"""Leakage-safe feature extraction and label-window construction from evolution snapshots."""

from __future__ import annotations

from collections import deque
from datetime import datetime
from math import log1p

from app.modules.evolution.models import EvolutionSnapshot, FileSnapshotStats
from app.modules.ml.models import FEATURE_NAMES, DatasetSummary, FeatureRow, WindowSpec


class FeatureExtractor:
    """Compute prior-only features at a commit boundary.

    `update(snapshot)` must be called with snapshots in chronological order before requesting
    feature vectors for that boundary. Every value is derived from `snapshot.files`, which holds
    cumulative statistics strictly before `snapshot.commit_sha` (see M4 `iter_snapshots`).
    """

    def __init__(self, window: WindowSpec) -> None:
        self._window = window
        self._previous: dict[str, FileSnapshotStats] = {}
        self._first_seen: dict[str, datetime] = {}
        self._recent_deltas: deque[dict[str, tuple[int, int]]] = deque(
            maxlen=window.lookback_commits
        )

    def update(self, snapshot: EvolutionSnapshot) -> None:
        delta: dict[str, tuple[int, int]] = {}
        for path, stats in snapshot.files.items():
            if path not in self._first_seen:
                self._first_seen[path] = snapshot.commit_date
            prev = self._previous.get(path)
            delta[path] = (
                max(0, stats.change_count - prev.change_count) if prev else stats.change_count,
                max(0, stats.churn - prev.churn) if prev else stats.churn,
            )
        self._recent_deltas.append(delta)
        self._previous = dict(snapshot.files)

    def vector(
        self, path: str, stats: FileSnapshotStats, commit_date: datetime
    ) -> dict[str, float]:
        recent_changes = 0
        recent_churn = 0
        for delta in self._recent_deltas:
            change, churn = delta.get(path, (0, 0))
            recent_changes += change
            recent_churn += churn
        denominator = max(1, stats.change_count)
        first_seen = self._first_seen.get(path, commit_date)
        age_days = max(0.0, (commit_date - first_seen).total_seconds() / 86400.0)
        return {
            "log_change_count": log1p(stats.change_count),
            "log_churn": log1p(stats.churn),
            "churn_per_change": stats.churn / denominator,
            "insertions_per_change": stats.insertions / denominator,
            "deletions_per_change": stats.deletions / denominator,
            "unique_contributors": float(stats.unique_contributors),
            "recent_change_rate": recent_changes / self._window.lookback_commits,
            "recent_churn": float(recent_churn),
            "days_since_first_seen": age_days,
        }

    def vectors_for_snapshot(self, snapshot: EvolutionSnapshot) -> dict[str, dict[str, float]]:
        """Return feature vectors for all alive files at the current boundary."""
        return {
            path: self.vector(path, stats, snapshot.commit_date)
            for path, stats in sorted(snapshot.files.items())
            if stats.is_alive
        }


def build_dataset(
    snapshots: list[EvolutionSnapshot], window: WindowSpec
) -> tuple[list[FeatureRow], DatasetSummary]:
    """Build rows with features strictly before commit i and labels in `[i+gap, i+gap+horizon)`."""
    warnings: list[str] = []
    extractor = FeatureExtractor(window)
    ordered = list(snapshots)
    rows: list[FeatureRow] = []
    excluded_trailing = 0
    n = len(ordered)

    for index, snapshot in enumerate(ordered):
        extractor.update(snapshot)
        end = index + window.gap_commits + window.horizon_commits
        complete = end <= n
        if not complete:
            # Still update feature state, but do not emit an incomplete fixed-horizon label.
            excluded_trailing += len([s for s in snapshot.files.values() if s.is_alive])
            continue
        future = ordered[index + window.gap_commits : end]
        changed: set[str] = set()
        for upcoming in future:
            changed.update(upcoming.changed_in_commit)
        for path, vector in extractor.vectors_for_snapshot(snapshot).items():
            rows.append(
                FeatureRow(
                    commit_index=index,
                    commit_sha=snapshot.commit_sha,
                    commit_date=snapshot.commit_date,
                    path=path,
                    features={name: vector[name] for name in FEATURE_NAMES},
                    label=1 if path in changed else 0,
                )
            )

    if excluded_trailing:
        warnings.append(
            f"Excluded {excluded_trailing} trailing row(s) whose fixed label window was incomplete."
        )
    positives = sum(row.label for row in rows)
    summary = DatasetSummary(
        rows=len(rows),
        positive_rows=positives,
        negative_rows=len(rows) - positives,
        active_commit_boundaries=len({row.commit_index for row in rows}),
        tracked_paths=len({row.path for row in rows}),
        first_commit_date=min((row.commit_date for row in rows), default=None),
        last_commit_date=max((row.commit_date for row in rows), default=None),
        excluded_trailing_rows=excluded_trailing,
        warnings=tuple(warnings),
    )
    return rows, summary
