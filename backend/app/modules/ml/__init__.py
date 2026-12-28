"""Module F — Experimental, leakage-safe instability prediction."""

from app.modules.ml.dataset import FeatureExtractor, build_dataset
from app.modules.ml.evaluation import build_folds, compute_metrics, predict_current
from app.modules.ml.models import (
    FEATURE_NAMES,
    ML_VERSION,
    CalibrationBin,
    CandidateResult,
    DatasetSummary,
    ExperimentStatus,
    ExplanationMethod,
    FeatureAttribution,
    FeatureRow,
    FoldEvaluation,
    InstabilityPrediction,
    MetricSummary,
    ModelKind,
    WindowSpec,
)
from app.modules.ml.service import PredictiveMLService

__all__ = [
    "FEATURE_NAMES",
    "ML_VERSION",
    "CalibrationBin",
    "CandidateResult",
    "DatasetSummary",
    "ExperimentStatus",
    "ExplanationMethod",
    "FeatureAttribution",
    "FeatureExtractor",
    "FeatureRow",
    "FoldEvaluation",
    "InstabilityPrediction",
    "MetricSummary",
    "ModelKind",
    "PredictiveMLService",
    "WindowSpec",
    "build_dataset",
    "build_folds",
    "compute_metrics",
    "predict_current",
]
