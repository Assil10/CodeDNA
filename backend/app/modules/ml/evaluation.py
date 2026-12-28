"""Purged time-based backtesting, calibration metrics, baselines, and attributions."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import pairwise
from math import log
from typing import Any

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

from app.modules.evolution.models import EvolutionSnapshot
from app.modules.ml.dataset import FeatureExtractor
from app.modules.ml.models import (
    FEATURE_NAMES,
    CalibrationBin,
    ExplanationMethod,
    FeatureAttribution,
    FeatureRow,
    FoldEvaluation,
    InstabilityPrediction,
    MetricSummary,
    ModelKind,
    WindowSpec,
)

SEED = 42
_N_BINS = 10
_LIMITATIONS = (
    "Experimental research output: a calibrated probability of future file changes, "
    "not a probability of defects or failures.",
    "Features use only prior evolution history; changes in team, process, or architecture "
    "are not represented.",
)


class _HistoricalFrequency:
    """Constant-probability baseline fitted on the training prevalence."""

    def __init__(self) -> None:
        self.probability: float = 0.0

    def fit(self, x: np.ndarray, y: np.ndarray) -> _HistoricalFrequency:
        self.probability = float(np.mean(y)) if len(y) else 0.0
        return self

    def predict_proba(self, x: np.ndarray) -> np.ndarray:
        p = float(np.clip(self.probability, 1e-6, 1 - 1e-6))
        return np.tile(np.array([1.0 - p, p], dtype=float), (len(x), 1))


@dataclass
class _Fold:
    fold_index: int
    split_commit_index: int
    purge_commits: int
    train: list[FeatureRow]
    test: list[FeatureRow]


@dataclass
class _FoldPrediction:
    fold: _Fold
    estimator: Any
    probabilities: np.ndarray


def _matrix(rows: list[FeatureRow]) -> np.ndarray:
    return np.array([[row.features[name] for name in FEATURE_NAMES] for row in rows], dtype=float)


def _labels(rows: list[FeatureRow]) -> np.ndarray:
    return np.array([row.label for row in rows], dtype=int)


def _logit(p: float) -> float:
    clipped = min(1.0 - 1e-6, max(1e-6, p))
    return log(clipped / (1.0 - clipped))


def _make_estimator(kind: ModelKind) -> Any:
    if kind == ModelKind.HISTORICAL_FREQUENCY:
        return _HistoricalFrequency()
    if kind == ModelKind.LOGISTIC_REGRESSION:
        return LogisticRegression(max_iter=1000, random_state=SEED)
    if kind == ModelKind.HIST_GRADIENT_BOOSTING:
        return HistGradientBoostingClassifier(
            max_iter=100,
            max_depth=3,
            learning_rate=0.05,
            min_samples_leaf=10,
            l2_regularization=1.0,
            random_state=SEED,
        )
    raise ValueError(f"Unsupported model: {kind}")


def _fit(kind: ModelKind, rows: list[FeatureRow]) -> Any:
    estimator = _make_estimator(kind)
    x = _matrix(rows)
    y = _labels(rows)
    if kind == ModelKind.LOGISTIC_REGRESSION:
        # Pipeline exposes the same fit/predict_proba interface while standardizing features.
        from sklearn.pipeline import Pipeline

        assert isinstance(estimator, LogisticRegression)
        pipeline = Pipeline([("scale", StandardScaler()), ("model", estimator)])
        pipeline.fit(x, y)
        return pipeline
    estimator.fit(x, y)
    return estimator


def _probabilities(estimator: Any, x: np.ndarray) -> np.ndarray:
    if len(x) == 0:
        return np.array([], dtype=float)
    return np.asarray(estimator.predict_proba(x)[:, 1], dtype=float)


def _rows_probabilities(estimator: Any, rows: list[FeatureRow]) -> np.ndarray:
    return _probabilities(estimator, _matrix(rows))


def build_folds(rows: list[FeatureRow], window: WindowSpec) -> list[_Fold]:
    """Create purged expanding-window folds ordered chronologically.

    Training uses commit_index < split - purge, test uses commit_index >= split, where
    purge = gap + horizon. This guarantees no training label window overlaps the test period.
    """
    purge = window.gap_commits + window.horizon_commits
    indices = sorted({row.commit_index for row in rows})
    if len(indices) < 2:
        return []
    low, high = indices[0], indices[-1]
    folds: list[_Fold] = []
    used_splits: set[int] = set()
    for step in range(1, window.n_folds + 1):
        fraction = step / (window.n_folds + 1)
        split = low + int((high - low) * fraction)
        if split in used_splits:
            continue
        used_splits.add(split)
        train = [row for row in rows if row.commit_index < split - purge]
        test = [row for row in rows if row.commit_index >= split]
        if len(train) < window.min_positive_samples + window.min_negative_samples:
            continue
        if len(test) < window.min_fold_test_rows:
            continue
        train_pos = sum(row.label for row in train)
        test_pos = sum(row.label for row in test)
        if train_pos < window.min_positive_samples:
            continue
        if len(train) - train_pos < window.min_negative_samples:
            continue
        if test_pos == 0 or test_pos == len(test):
            continue
        folds.append(
            _Fold(
                fold_index=len(folds),
                split_commit_index=split,
                purge_commits=purge,
                train=train,
                test=test,
            )
        )
    return folds


def select_threshold(y_true: np.ndarray, probabilities: np.ndarray) -> float:
    """Choose the F1-maximizing threshold on validation predictions (no test peeking)."""
    if len(probabilities) == 0 or np.allclose(probabilities, probabilities[0]):
        return 0.5
    candidates = np.unique(np.round(probabilities, 6))
    best_threshold = 0.5
    best_f1 = -1.0
    for threshold in candidates:
        score = float(f1_score(y_true, probabilities >= threshold, zero_division=0))
        if score > best_f1 + 1e-12:
            best_f1 = score
            best_threshold = float(threshold)
    return best_threshold


def compute_metrics(
    y_true: np.ndarray, probabilities: np.ndarray, threshold: float
) -> MetricSummary:
    n = len(y_true)
    positives = int(np.sum(y_true))
    notes: list[str] = []
    prevalence = positives / n if n else None
    pr_auc: float | None = None
    roc_auc: float | None = None
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    brier: float | None = None
    ece: float | None = None
    bins: list[CalibrationBin] = []

    if 0 < positives < n:
        pr_auc = float(average_precision_score(y_true, probabilities))
        roc_auc = float(roc_auc_score(y_true, probabilities))
        predictions = probabilities >= threshold
        precision = float(precision_score(y_true, predictions, zero_division=0))
        recall = float(recall_score(y_true, predictions, zero_division=0))
        f1 = float(f1_score(y_true, predictions, zero_division=0))
        brier = float(brier_score_loss(y_true, probabilities))
        bin_edges = np.linspace(0.0, 1.0, _N_BINS + 1)
        weighted_error = 0.0
        for lower, upper in pairwise(bin_edges):
            mask = (probabilities >= lower) & (
                probabilities < upper if upper < 1.0 else probabilities <= upper
            )
            count = int(np.sum(mask))
            if count == 0:
                continue
            mean_pred = float(np.mean(probabilities[mask]))
            observed = float(np.mean(y_true[mask]))
            weighted_error += (count / n) * abs(mean_pred - observed)
            bins.append(
                CalibrationBin(
                    lower=round(float(lower), 3),
                    upper=round(float(upper), 3),
                    count=count,
                    mean_predicted=round(mean_pred, 4),
                    observed_rate=round(observed, 4),
                )
            )
        ece = float(weighted_error)
    else:
        notes.append("PR-AUC, ROC-AUC, P/R/F1, Brier, and ECE require both classes in the fold.")

    return MetricSummary(
        sample_count=n,
        positive_count=positives,
        prevalence=prevalence,
        pr_auc=pr_auc,
        roc_auc=roc_auc,
        precision=precision,
        recall=recall,
        f1=f1,
        brier_score=brier,
        ece=ece,
        decision_threshold=threshold,
        calibration_bins=tuple(bins),
        notes=tuple(notes),
    )


def _run_folds(kind: ModelKind, folds: list[_Fold]) -> list[_FoldPrediction]:
    results: list[_FoldPrediction] = []
    for fold in folds:
        estimator = _fit(kind, fold.train)
        p = _rows_probabilities(estimator, fold.test)
        results.append(_FoldPrediction(fold=fold, estimator=estimator, probabilities=p))
    return results


def evaluate_candidate(
    kind: ModelKind,
    folds: list[_Fold],
    baseline_folds: list[_FoldPrediction],
) -> tuple[list[FoldEvaluation], MetricSummary, float | None]:
    """Return per-fold evaluations, pooled validation metrics, and held-out PR-AUC."""
    predictions = _run_folds(kind, folds)
    validation_y = (
        np.concatenate([_labels(p.fold.test) for p in predictions[:-1]])
        if len(predictions) > 1
        else np.array([], dtype=int)
    )
    validation_p = (
        np.concatenate([p.probabilities for p in predictions[:-1]])
        if len(predictions) > 1
        else np.array([], dtype=float)
    )
    threshold = select_threshold(validation_y, validation_p)
    validation_metrics = compute_metrics(validation_y, validation_p, threshold)

    baseline_val_y = (
        np.concatenate([_labels(p.fold.test) for p in baseline_folds[:-1]])
        if len(baseline_folds) > 1
        else np.array([], dtype=int)
    )
    baseline_val_p = (
        np.concatenate([p.probabilities for p in baseline_folds[:-1]])
        if len(baseline_folds) > 1
        else np.array([], dtype=float)
    )
    baseline_threshold = select_threshold(baseline_val_y, baseline_val_p)

    fold_evaluations: list[FoldEvaluation] = []
    for pred, baseline in zip(predictions, baseline_folds, strict=True):
        fold = pred.fold
        dates = sorted({row.commit_date for row in fold.test})
        fold_evaluations.append(
            FoldEvaluation(
                fold_index=fold.fold_index,
                split_commit_index=fold.split_commit_index,
                purge_commits=fold.purge_commits,
                train_rows=len(fold.train),
                test_rows=len(fold.test),
                train_date=max((row.commit_date for row in fold.train), default=None),
                test_first_date=dates[0] if dates else None,
                test_last_date=dates[-1] if dates else None,
                metrics=compute_metrics(_labels(fold.test), pred.probabilities, threshold),
                baseline_metrics=compute_metrics(
                    _labels(fold.test), baseline.probabilities, baseline_threshold
                ),
            )
        )
    return fold_evaluations, validation_metrics, fold_evaluations[-1].metrics.pr_auc


def _attributions(
    kind: ModelKind,
    estimator: Any,
    x: np.ndarray,
    training_rows: list[FeatureRow],
) -> tuple[ExplanationMethod, float, list[tuple[FeatureAttribution, ...]]]:
    """Compute per-row feature attributions with a clearly stated method."""
    n = len(x)
    if kind == ModelKind.HISTORICAL_FREQUENCY:
        assert isinstance(estimator, _HistoricalFrequency)
        log_odds = _logit(estimator.probability)
        return (
            ExplanationMethod.CONSTANT_BASELINE,
            log_odds,
            [() for _ in range(n)],
        )

    if kind == ModelKind.LOGISTIC_REGRESSION:
        from sklearn.pipeline import Pipeline

        assert isinstance(estimator, Pipeline)
        scaler: StandardScaler = estimator.named_steps["scale"]
        model: LogisticRegression = estimator.named_steps["model"]
        means = np.asarray(scaler.mean_, dtype=float)
        scales = np.asarray(scaler.scale_, dtype=float)
        coefs = np.asarray(model.coef_[0], dtype=float)
        intercept = float(model.intercept_[0])
        per_row: list[tuple[FeatureAttribution, ...]] = []
        for row_values in x:
            standardized = (row_values - means) / scales
            contributions = standardized * coefs
            per_row.append(
                tuple(
                    sorted(
                        (
                            FeatureAttribution(
                                feature=name,
                                value=round(float(value), 4),
                                contribution=round(float(contribution), 6),
                            )
                            for name, value, contribution in zip(
                                FEATURE_NAMES, row_values, contributions, strict=True
                            )
                        ),
                        key=lambda item: (-abs(item.contribution), item.feature),
                    )
                )
            )
        return ExplanationMethod.EXACT_LINEAR_LOG_ODDS, intercept, per_row

    # Non-linear model: local ablation against training medians (approximate, non-additive).
    per_row = []
    x_train = _matrix(training_rows)
    medians = np.median(x_train, axis=0)
    p_full = _probabilities(estimator, x)
    baseline = _logit(float(_probabilities(estimator, medians.reshape(1, -1))[0]))
    ablation_contributions: list[list[FeatureAttribution]] = []
    for i, row_values in enumerate(x):
        full_logit = _logit(float(p_full[i]))
        row_items: list[FeatureAttribution] = []
        for j, name in enumerate(FEATURE_NAMES):
            ablated = np.tile(row_values, (1, 1))
            ablated[0, j] = medians[j]
            p_ablated = float(_probabilities(estimator, ablated)[0])
            row_items.append(
                FeatureAttribution(
                    feature=name,
                    value=round(float(row_values[j]), 4),
                    contribution=round(full_logit - _logit(p_ablated), 6),
                    note="single-feature ablation vs training median; interactions unassigned",
                )
            )
        ablation_contributions.append(
            sorted(row_items, key=lambda item: (-abs(item.contribution), item.feature))
        )
        per_row.append(tuple(ablation_contributions[i]))
    return ExplanationMethod.FEATURE_ABLATION, baseline, per_row


def predict_current(
    kind: ModelKind,
    training_rows: list[FeatureRow],
    head_snapshot: EvolutionSnapshot,
    snapshots: list[EvolutionSnapshot],
    window: WindowSpec,
) -> tuple[InstabilityPrediction, ...]:
    """Fit the selected model on eligible history and predict all alive files at HEAD."""
    extractor = FeatureExtractor(window)
    for snapshot in snapshots:
        extractor.update(snapshot)
    extractor.update(head_snapshot)
    vectors = extractor.vectors_for_snapshot(head_snapshot)
    if not vectors:
        return ()
    paths = sorted(vectors)
    x = np.array([[vectors[path][name] for name in FEATURE_NAMES] for path in paths], dtype=float)
    estimator = _fit(kind, training_rows)
    probabilities = _probabilities(estimator, x)
    method, baseline_log_odds, attributions = _attributions(kind, estimator, x, training_rows)
    method_limitations = (
        "Attributions are exact standardized linear log-odds contributions."
        if method == ExplanationMethod.EXACT_LINEAR_LOG_ODDS
        else "Attributions are approximate single-feature ablations; interactions are not additive."
        if method == ExplanationMethod.FEATURE_ABLATION
        else "Baseline predicts one constant frequency for all files; no feature attributions."
    )
    return tuple(
        InstabilityPrediction(
            path=path,
            probability=round(float(probabilities[i]), 6),
            model=kind,
            explanation_method=method,
            baseline_log_odds=round(baseline_log_odds, 6),
            feature_attributions=attributions[i],
            limitations=(*_LIMITATIONS, method_limitations),
        )
        for i, path in enumerate(paths)
    )
