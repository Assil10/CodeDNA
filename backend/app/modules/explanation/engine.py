"""Deterministic natural-language explanations grounded strictly in stored evidence."""

from __future__ import annotations

from app.modules.explanation.models import EvidenceLine, GroundedExplanation
from app.modules.ml.models import InstabilityPrediction, MLExperiment
from app.modules.risk.models import RiskAssessment, RiskFinding


class ExplanationEngine:
    """Render prose from persisted metrics and evidence without inventing facts."""

    def explain_finding(self, finding: RiskFinding) -> GroundedExplanation:
        evidence = tuple(
            EvidenceLine(
                kind=item.kind,
                reference=item.reference,
                detail=item.detail,
            )
            for item in finding.evidence
        )
        summary = (
            f"{finding.category.value.replace('_', ' ').title()} ({finding.severity.value}, "
            f"score {finding.score:.3f}): {finding.explanation} "
            f"Formula: {finding.formula}."
        )
        confidence_note = (
            f"Evidence completeness {finding.evidence_completeness:.2f}; "
            f"confidence {finding.confidence:.2f} (an evidence-quality heuristic, "
            "not a defect probability)."
        )
        return GroundedExplanation(
            subject=finding.target,
            kind="risk_finding",
            summary=summary,
            formula=finding.formula,
            assumptions=finding.assumptions,
            evidence_lines=evidence,
            suggested_investigation=finding.suggested_investigation,
            confidence_note=confidence_note,
            limitations=finding.limitations,
            grounded_in=(finding.id,),
        )

    def explain_prediction(
        self, prediction: InstabilityPrediction, experiment: MLExperiment
    ) -> GroundedExplanation:
        method = prediction.explanation_method.value
        if prediction.feature_attributions:
            top = prediction.feature_attributions[:3]
            drivers = "; ".join(
                f"{item.feature} ({item.value:.2f}, {item.contribution:+.3f} log-odds)"
                for item in top
            )
            summary = (
                f"Estimated {prediction.probability:.1%} probability of changing in the next "
                f"{experiment.window.horizon_commits} commits (gap "
                f"{experiment.window.gap_commits}), using {prediction.model.value}. "
                f"Main {method} drivers: {drivers}."
            )
            evidence = tuple(
                EvidenceLine(
                    kind="feature_attribution",
                    reference=item.feature,
                    detail=(
                        f"value={item.value:.4f}; log-odds contribution={item.contribution:+.6f}"
                        + (f"; {item.note}" if item.note else "")
                    ),
                )
                for item in prediction.feature_attributions[:5]
            )
        else:
            summary = (
                f"Constant historical-frequency estimate of {prediction.probability:.1%} "
                f"for the next {experiment.window.horizon_commits} commits; no feature "
                "attributions are available because the baseline was selected."
            )
            evidence = ()

        held_out = experiment.held_out_metrics
        quality = (
            f"Held-out PR-AUC {held_out.pr_auc:.3f}, ECE {held_out.ece:.3f}"
            if held_out is not None and held_out.pr_auc is not None and held_out.ece is not None
            else "Held-out calibration metrics were unavailable."
        )
        confidence_note = (
            f"Experimental estimate, not a defect forecast; {quality}. "
            f"Explanation method: {method}."
        )
        return GroundedExplanation(
            subject=prediction.path,
            kind="ml_prediction",
            summary=summary,
            assumptions=("All features are derived solely from commits before this boundary.",),
            evidence_lines=evidence,
            suggested_investigation=(
                "Review recent churn and co-changing files listed in the evolution view before "
                "prioritizing refactoring or review."
            ),
            confidence_note=confidence_note,
            limitations=prediction.limitations,
            grounded_in=(f"ml:{experiment.ml_version}:{prediction.path}",),
        )

    def summarize_assessment(
        self, assessment: RiskAssessment, experiment: MLExperiment | None = None
    ) -> GroundedExplanation:
        parts = [
            f"Deterministic risk engine v{assessment.formula_version} produced "
            f"{len(assessment.findings)} findings across {assessment.history_commits} commits.",
        ]
        if experiment is not None:
            if experiment.status.value == "insufficient_data":
                parts.append(
                    f"Predictive ML reported insufficient data: {experiment.insufficient_reason}"
                )
            else:
                model = experiment.selected_model.value if experiment.selected_model else "unknown"
                pr_auc = (
                    f"{experiment.held_out_metrics.pr_auc:.3f}"
                    if experiment.held_out_metrics is not None
                    and experiment.held_out_metrics.pr_auc is not None
                    else "unavailable"
                )
                parts.append(
                    f"Experimental ML selected {model} with held-out PR-AUC {pr_auc} "
                    f"and {len(experiment.predictions)} file predictions."
                )
        evidence: list[EvidenceLine] = []
        if assessment.evidence_window:
            first, last = assessment.evidence_window
            start_label = first.isoformat() if first else "unknown"
            end_label = last.isoformat() if last else "unknown"
            evidence.append(
                EvidenceLine(
                    kind="evidence_window",
                    reference=assessment.commit_sha or "head",
                    detail=f"history from {start_label} to {end_label}",
                )
            )
        warnings = [*assessment.warnings, *(experiment.warnings if experiment else ())]
        return GroundedExplanation(
            subject=assessment.commit_sha or "repository",
            kind="assessment_summary",
            summary=" ".join(parts),
            assumptions=("Deterministic indicators and ML predictions are stored separately.",),
            evidence_lines=tuple(evidence),
            confidence_note=(
                f"{len(warnings)} analysis warning(s); inspect per-finding evidence and "
                "calibration before acting."
            ),
            limitations=(
                "Descriptive indicators and experimental predictions do not prove defects.",
                *(warnings if warnings else ()),
            ),
            grounded_in=tuple(finding.id for finding in assessment.findings[:10]),
        )
