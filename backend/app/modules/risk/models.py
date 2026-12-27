"""Evidence-first risk finding schemas (independent of probabilistic ML)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class RiskCategory(StrEnum):
    HOTSPOT = "hotspot"
    CHANGE_AMPLIFICATION = "change_amplification"
    STRUCTURAL_CYCLE = "structural_cycle"
    COMPLEXITY = "complexity"
    CONTRIBUTOR_CONCENTRATION = "contributor_concentration"
    TEMPORAL_COUPLING = "temporal_coupling"
    PACKAGE_CYCLE = "package_cycle"


class RiskSeverity(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class EvidenceItem(BaseModel):
    """A concrete, inspectable piece of evidence supporting a finding."""

    kind: str
    reference: str
    detail: str
    date: datetime | None = None


class RiskFinding(BaseModel):
    """A deterministic indicator with explicit formula, metrics, evidence, and caveats."""

    id: str
    category: RiskCategory
    severity: RiskSeverity
    target: str
    score: float = Field(ge=0, le=1)
    formula_version: str
    formula: str
    assumptions: tuple[str, ...]
    metrics: dict[str, float | int | str]
    evidence: tuple[EvidenceItem, ...]
    explanation: str
    suggested_investigation: str
    confidence: float = Field(ge=0, le=1)
    evidence_completeness: float = Field(ge=0, le=1)
    limitations: tuple[str, ...]


class RiskAssessment(BaseModel):
    """Deterministic findings for one commit, kept separate from ML predictions."""

    commit_sha: str | None = None
    formula_version: str
    findings: tuple[RiskFinding, ...] = ()
    analyzed_files: int = Field(ge=0)
    history_commits: int = Field(ge=0)
    evidence_window: tuple[datetime | None, datetime | None] | None = None
    warnings: tuple[str, ...] = ()
