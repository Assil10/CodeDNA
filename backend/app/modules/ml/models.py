"""Schemas for leakage-safe instability experiments and predictions."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

FEATURE_NAMES: tuple[str, ...] = (
    "log_change_count",
    "log_churn",
    "churn_per_change",
    "insertions_per_change",
    "deletions_per_change",
    "unique_contributors",
    "recent_change_rate",
    "recent_churn",
    "days_since_first_seen",
)

ML_VERSION = "1.0.0"


class ModelKind(StrEnum):
    HISTORICAL_FREQUENCY = "historical_frequency"
    LOGISTIC_REGRESSION = "logistic_regression"
    HIST_GRADIENT_BOOSTING = "hist_gradient_boosting"


class ExperimentStatus(StrEnum):
    EVALUATED = "evaluated"
    INSUFFICIENT_DATA = "insufficient_data"


class ExplanationMethod(StrEnum):
    EXACT_LINEAR_LOG_ODDS = "exact_linear_log_odds"
    FEATURE_ABLATION = "feature_ablation"
    CONSTANT_BASELINE = "constant_baseline"


class WindowSpec(BaseModel):
    """Fixed feature/label window semantics; no value uses target-commit information."""

    lookback_commits: int = Field(default=10, ge=2, le=100)
    gap_commits: int = Field(default=1, ge=1, le=50)
    horizon_commits: int = Field(default=5, ge=1, le=50)
    min_history_commits: int = Field(default=20, ge=5, le=5000)
    min_positive_samples: int = Field(default=20, ge=2, le=100000)
    min_negative_samples: int = Field(default=20, ge=2, le=100000)
    min_fold_test_rows: int = Field(default=10, ge=2, le=100000)
    min_validation_lift: float = Field(default=0.01, ge=0, le=0.5)
    n_folds: int = Field(default=3, ge=2, le=5)


class FeatureRow(BaseModel):
    commit_index: int
    commit_sha: str
    commit_date: datetime
    path: str
    features: dict[str, float]
    label: int = Field(ge=0, le=1)
    label_window_complete: bool = True


class DatasetSummary(BaseModel):
    rows: int = Field(ge=0)
    positive_rows: int = Field(ge=0)
    negative_rows: int = Field(ge=0)
    active_commit_boundaries: int = Field(ge=0)
    tracked_paths: int = Field(ge=0)
    first_commit_date: datetime | None = None
    last_commit_date: datetime | None = None
    excluded_trailing_rows: int = Field(ge=0)
    feature_names: tuple[str, ...] = FEATURE_NAMES
    warnings: tuple[str, ...] = ()

    @property
    def positive_rate(self) -> float:
        return self.positive_rows / self.rows if self.rows else 0.0


class CalibrationBin(BaseModel):
    lower: float
    upper: float
    count: int
    mean_predicted: float
    observed_rate: float


class MetricSummary(BaseModel):
    sample_count: int = Field(ge=0)
    positive_count: int = Field(ge=0)
    prevalence: float | None = None
    pr_auc: float | None = None
    roc_auc: float | None = None
    precision: float | None = None
    recall: float | None = None
    f1: float | None = None
    brier_score: float | None = None
    ece: float | None = None
    decision_threshold: float = 0.5
    calibration_bins: tuple[CalibrationBin, ...] = ()
    notes: tuple[str, ...] = ()


class FoldEvaluation(BaseModel):
    fold_index: int
    split_commit_index: int
    purge_commits: int
    train_rows: int
    test_rows: int
    train_date: datetime | None = None
    test_first_date: datetime | None = None
    test_last_date: datetime | None = None
    metrics: MetricSummary
    baseline_metrics: MetricSummary


class CandidateResult(BaseModel):
    model: ModelKind
    validation_pr_auc: float | None
    held_out_pr_auc: float | None
    beats_baseline_on_validation: bool


class FeatureAttribution(BaseModel):
    feature: str
    value: float
    contribution: float
    note: str = ""


class InstabilityPrediction(BaseModel):
    path: str
    probability: float = Field(ge=0, le=1)
    model: ModelKind
    explanation_method: ExplanationMethod
    baseline_log_odds: float
    feature_attributions: tuple[FeatureAttribution, ...]
    limitations: tuple[str, ...]


class MLExperiment(BaseModel):
    """A fully auditable backtest and optional current-state prediction set."""

    status: ExperimentStatus
    ml_version: str = ML_VERSION
    insufficient_reason: str | None = None
    window: WindowSpec
    dataset: DatasetSummary
    selected_model: ModelKind | None = None
    decision_threshold: float | None = None
    folds: tuple[FoldEvaluation, ...] = ()
    validation_metrics: MetricSummary | None = None
    held_out_metrics: MetricSummary | None = None
    baseline_held_out_metrics: MetricSummary | None = None
    candidate_results: tuple[CandidateResult, ...] = ()
    beats_baseline: bool | None = None
    predictions: tuple[InstabilityPrediction, ...] = ()
    warnings: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
