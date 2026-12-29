"""Grounded explanation and JSON/PDF reporting tests."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from app.core.redaction import redact_secrets
from app.modules.explanation.engine import ExplanationEngine
from app.modules.ml.models import (
    DatasetSummary,
    ExperimentStatus,
    ExplanationMethod,
    FeatureAttribution,
    InstabilityPrediction,
    MetricSummary,
    MLExperiment,
    ModelKind,
    WindowSpec,
)
from app.modules.reporting.service import ReportService
from app.modules.risk.models import (
    EvidenceItem,
    RiskAssessment,
    RiskCategory,
    RiskFinding,
    RiskSeverity,
)


def _finding() -> RiskFinding:
    return RiskFinding(
        id="1.0.0:hotspot:pkg/core.py",
        category=RiskCategory.HOTSPOT,
        severity=RiskSeverity.HIGH,
        target="pkg/core.py",
        score=0.78,
        formula_version="1.0.0",
        formula="0.6 * churn_norm + 0.4 * complexity_norm",
        assumptions=("churn = insertions + deletions",),
        metrics={"churn": 120, "cyclomatic": 14},
        evidence=(
            EvidenceItem(
                kind="commit",
                reference="abc123def456",
                detail="refactor core with AWS_KEY=AKIAIOSFODNN7EXAMPLE",
                date=datetime(2025, 1, 2, tzinfo=UTC),
            ),
        ),
        explanation="High churn combined with elevated complexity.",
        suggested_investigation="Review commits and split responsibilities.",
        confidence=0.82,
        evidence_completeness=0.67,
        limitations=("Heuristic indicator; not a defect probability.",),
    )


def _experiment(status: ExperimentStatus = ExperimentStatus.EVALUATED) -> MLExperiment:
    prediction = InstabilityPrediction(
        path="pkg/core.py",
        probability=0.72,
        model=ModelKind.LOGISTIC_REGRESSION,
        explanation_method=ExplanationMethod.EXACT_LINEAR_LOG_ODDS,
        baseline_log_odds=-1.1,
        feature_attributions=(
            FeatureAttribution(feature="log_churn", value=4.8, contribution=0.65),
            FeatureAttribution(feature="log_change_count", value=3.2, contribution=0.32),
        ),
        limitations=("Experimental change estimate, not a defect probability.",),
    )
    return MLExperiment(
        status=status,
        insufficient_reason=(
            "Too few folds" if status == ExperimentStatus.INSUFFICIENT_DATA else None
        ),
        window=WindowSpec(),
        dataset=DatasetSummary(
            rows=100,
            positive_rows=60,
            negative_rows=40,
            active_commit_boundaries=10,
            tracked_paths=10,
            excluded_trailing_rows=0,
        ),
        selected_model=(
            ModelKind.LOGISTIC_REGRESSION if status == ExperimentStatus.EVALUATED else None
        ),
        held_out_metrics=MetricSummary(sample_count=40, positive_count=24, pr_auc=0.71, ece=0.05)
        if status == ExperimentStatus.EVALUATED
        else None,
        predictions=(prediction,) if status == ExperimentStatus.EVALUATED else (),
    )


def test_redaction_removes_secret_formats() -> None:
    text = (
        "key AKIAIOSFODNN7EXAMPLE ghp_abcdefghijklmnopqrstuvwxyz0123456789 "
        "https://user:hunter2@github.com/org/repo password=supersecret123"
    )
    cleaned = redact_secrets(text)
    assert "AKIAIOSFODNN7EXAMPLE" not in cleaned
    assert "ghp_abcdefghijklmnopqrstuvwxyz0123456789" not in cleaned
    assert "hunter2" not in cleaned
    assert "supersecret123" not in cleaned
    assert "[REDACTED" in cleaned


def test_explanations_are_grounded_in_stored_evidence() -> None:
    engine = ExplanationEngine()
    finding = _finding()
    finding_explanation = engine.explain_finding(finding)
    assert finding_explanation.subject == "pkg/core.py"
    assert finding.formula in finding_explanation.summary
    assert finding_explanation.evidence_lines[0].reference == "abc123def456"
    assert "0.82" in finding_explanation.confidence_note

    assessment = RiskAssessment(
        formula_version="1.0.0",
        findings=(finding,),
        analyzed_files=5,
        history_commits=10,
        evidence_window=(datetime(2025, 1, 1, tzinfo=UTC), datetime(2025, 1, 5, tzinfo=UTC)),
    )
    experiment = _experiment()
    prediction_explanation = engine.explain_prediction(experiment.predictions[0], experiment)
    assert "exact_linear_log_odds" in prediction_explanation.confidence_note
    assert any("log_churn" in line.reference for line in prediction_explanation.evidence_lines)
    assert "[REDACTED_AWS_KEY]" in redact_secrets(finding.evidence[0].detail)

    summary = engine.summarize_assessment(assessment, experiment)
    assert "1 findings" in summary.summary
    assert "PR-AUC 0.710" in summary.summary
    assert summary.evidence_lines[0].kind == "evidence_window"


def test_report_json_and_pdf_for_evaluated_and_insufficient_data() -> None:
    service = ReportService()
    assessment = RiskAssessment(
        formula_version="1.0.0",
        findings=(_finding(),),
        analyzed_files=5,
        history_commits=10,
    )
    for status in (ExperimentStatus.EVALUATED, ExperimentStatus.INSUFFICIENT_DATA):
        report = service.build(
            run_id="run-123",
            repository="sample-repo",
            assessment=assessment,
            experiment=_experiment(status),
        )
        parsed = json.loads(service.to_json(report))
        assert parsed["report_version"] == "1.0.0"
        assert parsed["run_id"] == "run-123"
        assert len(parsed["risk_assessment"]["findings"]) == 1
        pdf = service.to_pdf(report)
        assert pdf.startswith(b"%PDF-")
        assert len(pdf) > 500
