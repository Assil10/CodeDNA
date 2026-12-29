"""Structured report schema shared by JSON and PDF renderers."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.modules.explanation.models import GroundedExplanation
from app.modules.ml.models import MLExperiment
from app.modules.risk.models import RiskAssessment


class CodeDNAReport(BaseModel):
    report_version: str = "1.0.0"
    generated_at: datetime
    run_id: str
    repository: str
    commit_sha: str | None = None
    summary: GroundedExplanation
    risk_assessment: RiskAssessment
    ml_experiment: MLExperiment
    warnings: tuple[str, ...] = Field(default_factory=tuple)
