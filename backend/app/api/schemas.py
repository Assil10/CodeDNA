"""API request/response models with secret redaction and no server path disclosure."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.core.redaction import redact_secrets
from app.db.models import (
    AnalysisRunRow,
    ArtifactRow,
    CoChangeRow,
    CommitRow,
    FileMetricRow,
    MlExperimentRow,
    RepositoryRow,
    RiskFindingRow,
)
from app.modules.explanation.models import GroundedExplanation
from app.modules.git_intel.models import RepositorySource
from app.modules.ml.models import MLExperiment
from app.modules.risk.models import RiskAssessment, RiskFinding


class AnalysisRequest(BaseModel):
    source: RepositorySource
    branch: str | None = None


class AnalysisRerunRequest(BaseModel):
    branch: str | None = None


class RepositoryRead(BaseModel):
    id: str
    name: str
    source_kind: str
    head_sha: str | None = None
    default_branch: str | None = None
    is_shallow: bool
    created_at: datetime
    updated_at: datetime
    latest_run_id: str | None = None
    latest_run_status: str | None = None

    @classmethod
    def from_row(
        cls,
        row: RepositoryRow,
        *,
        latest_run_id: str | None = None,
        latest_run_status: str | None = None,
    ) -> RepositoryRead:
        return cls(
            id=row.id,
            name=redact_secrets(row.name),
            source_kind=row.source_kind,
            head_sha=row.head_sha,
            default_branch=row.default_branch,
            is_shallow=row.is_shallow,
            created_at=row.created_at,
            updated_at=row.updated_at,
            latest_run_id=latest_run_id,
            latest_run_status=latest_run_status,
        )


class RunSummaryRead(BaseModel):
    id: str
    repository_id: str
    commit_sha: str | None = None
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    error_message: str | None = None
    warnings: tuple[str, ...] = ()
    summary: dict[str, object] = Field(default_factory=dict)

    @classmethod
    def from_row(cls, row: AnalysisRunRow) -> RunSummaryRead:
        return cls(
            id=row.id,
            repository_id=row.repository_id,
            commit_sha=row.commit_sha,
            status=row.status,
            started_at=row.started_at,
            finished_at=row.finished_at,
            error_message=redact_secrets(row.error_message) if row.error_message else None,
            warnings=tuple(redact_secrets(w) for w in row.warnings),
            summary=row.summary,
        )


class FileChangeRead(BaseModel):
    path: str
    old_path: str | None = None
    kind: str
    insertions: int
    deletions: int
    is_binary: bool


class CommitRead(BaseModel):
    sha: str
    parents: tuple[str, ...] = ()
    author_name: str
    author_email: str
    author_date: datetime
    committer_name: str
    committer_email: str
    committer_date: datetime
    message: str
    is_merge: bool
    changes: tuple[FileChangeRead, ...] = ()

    @classmethod
    def from_row(cls, row: CommitRow) -> CommitRead:
        return cls(
            sha=row.sha,
            parents=tuple(row.parents),
            author_name=redact_secrets(row.author_name),
            author_email=row.author_email,
            author_date=row.author_date,
            committer_name=redact_secrets(row.committer_name),
            committer_email=row.committer_email,
            committer_date=row.committer_date,
            message=redact_secrets(row.message),
            is_merge=row.is_merge,
            changes=tuple(
                FileChangeRead(
                    path=c.path,
                    old_path=c.old_path,
                    kind=c.kind,
                    insertions=c.insertions,
                    deletions=c.deletions,
                    is_binary=c.is_binary,
                )
                for c in row.changes
            ),
        )


class FileMetricRead(BaseModel):
    path: str
    change_count: int
    insertions: int
    deletions: int
    churn: int
    unique_contributors: int
    is_alive: bool
    complexity: int | None = None
    function_count: int | None = None
    sloc: int | None = None
    fan_in: int
    fan_out: int
    aliases: tuple[str, ...] = ()


class CoChangeRead(BaseModel):
    source: str
    target: str
    co_change_count: int
    jaccard: float
    confidence: float
    first_commit_sha: str
    last_commit_sha: str


class EvidenceRead(BaseModel):
    kind: str
    reference: str
    detail: str
    date: datetime | None = None


class FindingRead(BaseModel):
    id: str
    category: str
    severity: str
    target: str
    score: float
    formula_version: str
    formula: str
    assumptions: tuple[str, ...] = ()
    metrics: dict[str, object] = Field(default_factory=dict)
    evidence: tuple[EvidenceRead, ...] = ()
    explanation: str
    suggested_investigation: str
    confidence: float
    evidence_completeness: float
    limitations: tuple[str, ...] = ()
    grounded_explanation: GroundedExplanation

    @classmethod
    def from_row(cls, row: RiskFindingRow) -> FindingRead:
        from app.modules.explanation.engine import ExplanationEngine

        finding = RiskFinding.model_validate(
            {
                "id": row.finding_id,
                "category": row.category,
                "severity": row.severity,
                "target": row.target,
                "score": row.score,
                "formula_version": row.formula_version,
                "formula": row.formula,
                "assumptions": row.assumptions,
                "metrics": row.metrics,
                "evidence": row.evidence,
                "explanation": row.explanation,
                "suggested_investigation": row.suggested_investigation,
                "confidence": row.confidence,
                "evidence_completeness": row.evidence_completeness,
                "limitations": row.limitations,
            }
        )
        return cls(
            id=row.finding_id,
            category=row.category,
            severity=row.severity,
            target=row.target,
            score=row.score,
            formula_version=row.formula_version,
            formula=row.formula,
            assumptions=tuple(row.assumptions),
            metrics=row.metrics,
            evidence=tuple(EvidenceRead.model_validate(e) for e in row.evidence),
            explanation=row.explanation,
            suggested_investigation=row.suggested_investigation,
            confidence=row.confidence,
            evidence_completeness=row.evidence_completeness,
            limitations=tuple(row.limitations),
            grounded_explanation=ExplanationEngine().explain_finding(finding),
        )


class ArtifactRead(BaseModel):
    id: str
    kind: str
    relative_path: str
    checksum_sha256: str
    size_bytes: int
    media_type: str


class ExperimentRead(BaseModel):
    experiment: MLExperiment
    summary_explanation: GroundedExplanation
    prediction_explanations: dict[str, GroundedExplanation]

    @classmethod
    def from_row(cls, row: MlExperimentRow | None) -> ExperimentRead | None:
        if row is None:
            return None
        from app.modules.explanation.engine import ExplanationEngine

        experiment = MLExperiment.model_validate(
            {
                "status": row.status,
                "insufficient_reason": row.insufficient_reason,
                "ml_version": row.ml_version,
                "window": row.window,
                "dataset": row.dataset,
                "selected_model": row.selected_model,
                "decision_threshold": row.decision_threshold,
                "folds": row.folds,
                "validation_metrics": row.validation_metrics,
                "held_out_metrics": row.held_out_metrics,
                "baseline_held_out_metrics": row.baseline_held_out_metrics,
                "candidate_results": row.candidate_results,
                "beats_baseline": row.beats_baseline,
                "predictions": [
                    {
                        "path": p.path,
                        "probability": p.probability,
                        "model": p.model,
                        "explanation_method": p.explanation_method,
                        "baseline_log_odds": p.baseline_log_odds,
                        "feature_attributions": p.feature_attributions,
                        "limitations": p.limitations,
                    }
                    for p in row.predictions
                ],
                "warnings": row.warnings,
                "limitations": row.limitations,
            }
        )
        engine = ExplanationEngine()
        return cls(
            experiment=experiment,
            summary_explanation=engine.summarize_assessment(_empty_assessment(), experiment),
            prediction_explanations={
                p.path: engine.explain_prediction(p, experiment) for p in experiment.predictions
            },
        )


def _empty_assessment() -> RiskAssessment:
    return RiskAssessment(
        formula_version="",
        findings=(),
        analyzed_files=0,
        history_commits=0,
        evidence_window=(None, None),
        warnings=(),
    )


class RunDetailRead(BaseModel):
    summary: RunSummaryRead
    file_metrics: tuple[FileMetricRead, ...] = ()
    co_changes: tuple[CoChangeRead, ...] = ()
    findings: tuple[FindingRead, ...] = ()
    ml_experiment: ExperimentRead | None = None
    artifacts: tuple[ArtifactRead, ...] = ()


def file_metric_read(row: FileMetricRow) -> FileMetricRead:
    return FileMetricRead(
        path=row.path,
        change_count=row.change_count,
        insertions=row.insertions,
        deletions=row.deletions,
        churn=row.churn,
        unique_contributors=row.unique_contributors,
        is_alive=row.is_alive,
        complexity=row.complexity,
        function_count=row.function_count,
        sloc=row.sloc,
        fan_in=row.fan_in,
        fan_out=row.fan_out,
        aliases=tuple(row.aliases),
    )


def co_change_read(row: CoChangeRow) -> CoChangeRead:
    return CoChangeRead(
        source=row.source,
        target=row.target,
        co_change_count=row.co_change_count,
        jaccard=row.jaccard,
        confidence=row.confidence,
        first_commit_sha=row.first_commit_sha,
        last_commit_sha=row.last_commit_sha,
    )


def artifact_read(row: ArtifactRow) -> ArtifactRead:
    return ArtifactRead(
        id=row.id,
        kind=row.kind,
        relative_path=row.relative_path,
        checksum_sha256=row.checksum_sha256,
        size_bytes=row.size_bytes,
        media_type=row.media_type,
    )
