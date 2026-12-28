"""Orchestration for honest, temporally validated instability prediction experiments."""

from __future__ import annotations

import numpy as np

from app.modules.evolution.models import EvolutionSnapshot
from app.modules.ml.dataset import build_dataset
from app.modules.ml.evaluation import (
    _labels,
    _run_folds,
    build_folds,
    compute_metrics,
    evaluate_candidate,
    predict_current,
    select_threshold,
)
from app.modules.ml.models import (
    CandidateResult,
    DatasetSummary,
    ExperimentStatus,
    FoldEvaluation,
    InstabilityPrediction,
    MLExperiment,
    ModelKind,
    WindowSpec,
)

DEFAULT_CANDIDATES: tuple[ModelKind, ...] = (
    ModelKind.LOGISTIC_REGRESSION,
    ModelKind.HIST_GRADIENT_BOOSTING,
)

_LIMITATIONS = (
    "Experimental module-change prediction; not a defect, security, or failure forecast.",
    "Training and backtesting use only prior evolution features captured in M4 snapshots; "
    "current static complexity is intentionally excluded to avoid temporal leakage.",
    "Expanding-window folds are purged by gap + horizon commits, but hyperparameter and model "
    "selection on validation folds can still introduce optimistic bias.",
    "Ranking quality (PR-AUC) matters more than raw probability values on skewed change labels; "
    "inspect calibration bins and Brier/ECE before trusting probabilities.",
)


class PredictiveMLService:
    """Backtest candidate models against a historical-frequency baseline, then predict HEAD."""

    def run(
        self,
        snapshots: list[EvolutionSnapshot],
        head_snapshot: EvolutionSnapshot,
        *,
        window: WindowSpec | None = None,
        candidates: tuple[ModelKind, ...] = DEFAULT_CANDIDATES,
    ) -> MLExperiment:
        spec = window or WindowSpec()
        rows, dataset = build_dataset(snapshots, spec)
        warnings = list(dataset.warnings)
        folds = build_folds(rows, spec)

        reason = self._insufficiency_reason(len(snapshots), dataset, len(folds), spec)
        if reason is not None:
            warnings.append(reason)
            return MLExperiment(
                status=ExperimentStatus.INSUFFICIENT_DATA,
                insufficient_reason=reason,
                window=spec,
                dataset=dataset,
                warnings=tuple(warnings),
                limitations=_LIMITATIONS,
            )

        baseline_folds = _run_folds(ModelKind.HISTORICAL_FREQUENCY, folds)
        baseline_val_y = np.concatenate([_labels(p.fold.test) for p in baseline_folds[:-1]])
        baseline_val_p = np.concatenate([p.probabilities for p in baseline_folds[:-1]])
        baseline_threshold = select_threshold(baseline_val_y, baseline_val_p)
        baseline_validation = compute_metrics(baseline_val_y, baseline_val_p, baseline_threshold)
        baseline_held_out = baseline_folds[-1]
        baseline_held_out_metrics = compute_metrics(
            _labels(baseline_held_out.fold.test),
            baseline_held_out.probabilities,
            baseline_threshold,
        )
        baseline_fold_evals: list[FoldEvaluation] = []
        for baseline in baseline_folds:
            fold = baseline.fold
            dates = sorted({row.commit_date for row in fold.test})
            baseline_metrics = compute_metrics(
                _labels(fold.test), baseline.probabilities, baseline_threshold
            )
            baseline_fold_evals.append(
                FoldEvaluation(
                    fold_index=fold.fold_index,
                    split_commit_index=fold.split_commit_index,
                    purge_commits=fold.purge_commits,
                    train_rows=len(fold.train),
                    test_rows=len(fold.test),
                    train_date=max((row.commit_date for row in fold.train), default=None),
                    test_first_date=dates[0] if dates else None,
                    test_last_date=dates[-1] if dates else None,
                    metrics=baseline_metrics,
                    baseline_metrics=baseline_metrics,
                )
            )

        evaluations = {}
        candidate_results: list[CandidateResult] = []
        for kind in candidates:
            fold_evals, validation_metrics, held_out_pr_auc = evaluate_candidate(
                kind, folds, baseline_folds
            )
            evaluations[kind] = (fold_evals, validation_metrics)
            beats_val = (
                validation_metrics.pr_auc is not None
                and baseline_validation.pr_auc is not None
                and validation_metrics.pr_auc
                > baseline_validation.pr_auc + spec.min_validation_lift
            )
            candidate_results.append(
                CandidateResult(
                    model=kind,
                    validation_pr_auc=validation_metrics.pr_auc,
                    held_out_pr_auc=held_out_pr_auc,
                    beats_baseline_on_validation=beats_val,
                )
            )

        eligible = [
            result
            for result in candidate_results
            if result.beats_baseline_on_validation and result.validation_pr_auc is not None
        ]
        if eligible:
            winner = max(eligible, key=lambda item: item.validation_pr_auc or 0.0)
            selected = winner.model
            selected_fold_evals, selected_validation = evaluations[selected]
            held_out_metrics = selected_fold_evals[-1].metrics
            beats_baseline = (
                held_out_metrics.pr_auc is not None
                and baseline_held_out_metrics.pr_auc is not None
                and held_out_metrics.pr_auc
                > baseline_held_out_metrics.pr_auc + spec.min_validation_lift
            )
            decision_threshold = held_out_metrics.decision_threshold
            if not beats_baseline:
                warnings.append(
                    "The selected model beat the baseline on validation folds but not on the "
                    "held-out fold; treat the ML result as unproven for this repository."
                )
        else:
            selected = ModelKind.HISTORICAL_FREQUENCY
            selected_validation = baseline_validation
            held_out_metrics = baseline_held_out_metrics
            beats_baseline = False
            decision_threshold = None
            warnings.append(
                "No candidate model beat the historical-frequency baseline on validation folds; "
                "returning the baseline without ML predictions advantage."
            )

        purge = spec.gap_commits + spec.horizon_commits
        train_cutoff = max(row.commit_index for row in rows) + 1 - purge
        training_rows = [row for row in rows if row.commit_index < train_cutoff]
        prediction_rows: tuple[InstabilityPrediction, ...] = ()
        if not training_rows:
            warnings.append(
                "No eligible training rows remained after purging; predictions omitted."
            )
        else:
            prediction_rows = predict_current(
                selected, training_rows, head_snapshot, snapshots, spec
            )

        return MLExperiment(
            status=ExperimentStatus.EVALUATED,
            window=spec,
            dataset=dataset,
            selected_model=selected,
            decision_threshold=decision_threshold,
            folds=evaluations[selected][0] if selected in evaluations else baseline_fold_evals,
            validation_metrics=selected_validation,
            held_out_metrics=held_out_metrics,
            baseline_held_out_metrics=baseline_held_out_metrics,
            candidate_results=tuple(candidate_results),
            beats_baseline=beats_baseline,
            predictions=prediction_rows,
            warnings=tuple(warnings),
            limitations=_LIMITATIONS,
        )

    @staticmethod
    def _insufficiency_reason(
        n_snapshots: int, dataset: DatasetSummary, n_folds: int, spec: WindowSpec
    ) -> str | None:
        if n_snapshots < spec.min_history_commits:
            return (
                f"Insufficient history: {n_snapshots} commit boundaries available, "
                f"at least {spec.min_history_commits} required for validated prediction."
            )
        if dataset.positive_rows < spec.min_positive_samples:
            return (
                f"Insufficient positive samples: {dataset.positive_rows} vs required "
                f"{spec.min_positive_samples}."
            )
        if dataset.negative_rows < spec.min_negative_samples:
            return (
                f"Insufficient negative samples: {dataset.negative_rows} vs required "
                f"{spec.min_negative_samples}."
            )
        if n_folds < 2:
            return (
                "Insufficient history for at least two purged expanding-window folds "
                "(one for threshold/model selection and one held-out test fold)."
            )
        return None
