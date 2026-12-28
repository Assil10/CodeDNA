"""Tests for purged splits, metrics, calibration, baseline, and attribution methods."""

from __future__ import annotations

import numpy as np

from app.modules.ml.dataset import build_dataset
from app.modules.ml.evaluation import build_folds, compute_metrics, select_threshold
from app.modules.ml.models import WindowSpec
from tests.test_ml_dataset import sample_snapshots


def test_purged_folds_prevent_label_overlap() -> None:
    window = WindowSpec(
        lookback_commits=5,
        gap_commits=2,
        horizon_commits=3,
        min_positive_samples=4,
        min_negative_samples=4,
        min_fold_test_rows=5,
        n_folds=3,
    )
    rows, _ = build_dataset(sample_snapshots(60), window)
    folds = build_folds(rows, window)
    assert len(folds) >= 2
    purge = window.gap_commits + window.horizon_commits
    for fold in folds:
        assert fold.purge_commits == purge
        max_train_label_end = max(row.commit_index for row in fold.train) + purge
        assert max_train_label_end < fold.split_commit_index
        assert all(row.commit_index >= fold.split_commit_index for row in fold.test)
        assert all(row.commit_index < fold.split_commit_index - purge for row in fold.train)


def test_metrics_and_calibration_bins() -> None:
    y = np.array([1, 0, 1, 0, 1, 0], dtype=int)
    p = np.array([0.9, 0.1, 0.8, 0.2, 0.6, 0.4], dtype=float)
    metrics = compute_metrics(y, p, 0.5)
    assert metrics.pr_auc == 1.0
    assert metrics.roc_auc == 1.0
    assert metrics.precision == 1.0
    assert metrics.recall == 1.0
    assert metrics.f1 == 1.0
    assert 0 <= (metrics.brier_score or 1) < 0.1
    assert 0 <= (metrics.ece or 1) < 0.5
    assert sum(bin.count for bin in metrics.calibration_bins) == 6
    assert metrics.prevalence == 0.5
    assert select_threshold(y, p) <= 0.6


def test_single_class_metrics_are_not_fabricated() -> None:
    y = np.ones(5, dtype=int)
    p = np.array([0.2, 0.4, 0.6, 0.8, 0.9])
    metrics = compute_metrics(y, p, 0.5)
    assert metrics.pr_auc is None
    assert metrics.brier_score is None
    assert metrics.ece is None
    assert metrics.calibration_bins == ()
    assert metrics.notes
