"""Report generation with deterministic JSON and ReportLab PDF renderers."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.core.redaction import redact_secrets
from app.modules.explanation.engine import ExplanationEngine
from app.modules.ml.models import MLExperiment
from app.modules.reporting.models import CodeDNAReport
from app.modules.risk.models import RiskAssessment


class ReportService:
    """Assemble grounded JSON reports and render them to PDF without external services."""

    def __init__(self, explanation_engine: ExplanationEngine | None = None) -> None:
        self._explanations = explanation_engine or ExplanationEngine()

    def build(
        self,
        *,
        run_id: str,
        repository: str,
        assessment: RiskAssessment,
        experiment: MLExperiment,
    ) -> CodeDNAReport:
        summary = self._explanations.summarize_assessment(assessment, experiment)
        warnings = tuple(dict.fromkeys([*assessment.warnings, *experiment.warnings]))
        return CodeDNAReport(
            generated_at=datetime.now(UTC),
            run_id=run_id,
            repository=repository,
            commit_sha=assessment.commit_sha,
            summary=summary,
            risk_assessment=assessment,
            ml_experiment=experiment,
            warnings=warnings,
        )

    def to_json(self, report: CodeDNAReport) -> str:
        return redact_secrets(json.dumps(report.model_dump(mode="json"), indent=2, sort_keys=True))

    def to_pdf(self, report: CodeDNAReport) -> bytes:
        buffer = io.BytesIO()
        doc = SimpleDocTemplate(
            buffer,
            pagesize=A4,
            title=f"CodeDNA Report {report.run_id}",
            author="CodeDNA",
        )
        styles = getSampleStyleSheet()
        story: list[object] = [
            Paragraph("CodeDNA Repository Intelligence Report", styles["Title"]),
            Spacer(1, 12),
            Paragraph(
                f"Run: {escape(redact_secrets(report.run_id))} &middot; Repository: "
                f"{escape(redact_secrets(report.repository))}"
                f" &middot; Commit: {escape(report.commit_sha or 'unknown')}",
                styles["Normal"],
            ),
            Spacer(1, 10),
            Paragraph("Summary", styles["Heading2"]),
            Paragraph(escape(redact_secrets(report.summary.summary)), styles["BodyText"]),
            Paragraph(escape(redact_secrets(report.summary.confidence_note)), styles["BodyText"]),
            Spacer(1, 10),
            Paragraph("Deterministic Risk Findings", styles["Heading2"]),
        ]

        rows: list[list[str]] = [["Category", "Severity", "Score", "Target", "Confidence"]]
        for finding in report.risk_assessment.findings:
            rows.append(
                [
                    escape(finding.category.value),
                    escape(finding.severity.value),
                    f"{finding.score:.3f}",
                    escape(redact_secrets(finding.target[:80])),
                    f"{finding.confidence:.2f}",
                ]
            )
        if len(rows) == 1:
            rows.append(["-", "-", "-", "No deterministic findings", "-"])
        table = Table(rows, repeatRows=1, hAlign="LEFT")
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ]
            )
        )
        story.extend(
            [table, Spacer(1, 12), Paragraph("Experimental Prediction", styles["Heading2"])]
        )

        experiment = report.ml_experiment
        if experiment.status.value == "insufficient_data":
            story.append(
                Paragraph(
                    "Insufficient data: "
                    + escape(redact_secrets(experiment.insufficient_reason or "unknown")),
                    styles["BodyText"],
                )
            )
        else:
            held = experiment.held_out_metrics
            baseline = experiment.baseline_held_out_metrics
            model = experiment.selected_model.value if experiment.selected_model else "unknown"
            held_pr_auc = (
                f"{held.pr_auc:.3f}" if held and held.pr_auc is not None else "unavailable"
            )
            baseline_pr_auc = (
                f"{baseline.pr_auc:.3f}"
                if baseline and baseline.pr_auc is not None
                else "unavailable"
            )
            ece = f"{held.ece:.3f}" if held and held.ece is not None else "unavailable"
            metrics_text = (
                f"Selected model: {escape(model)}; held-out PR-AUC: {held_pr_auc}; "
                f"baseline PR-AUC: {baseline_pr_auc}; ECE: {ece}."
            )
            story.append(Paragraph(metrics_text, styles["BodyText"]))
            story.append(
                Paragraph(
                    "Highest-probability file: "
                    + escape(
                        redact_secrets(
                            max(experiment.predictions, key=lambda p: p.probability).path
                            if experiment.predictions
                            else "none"
                        )
                    ),
                    styles["BodyText"],
                )
            )

        story.append(Spacer(1, 10))
        story.append(Paragraph("Warnings and Limitations", styles["Heading2"]))
        for note in [*report.warnings, *report.summary.limitations]:
            story.append(Paragraph("&bull; " + escape(redact_secrets(note)), styles["BodyText"]))
        doc.build(story)
        return buffer.getvalue()
