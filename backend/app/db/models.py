"""Normalized relational schema for repositories, runs, history, graphs, findings, and ML."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base, TimestampMixin, utc_now

# Portable JSON type: JSONB on PostgreSQL, JSON elsewhere (e.g. SQLite in tests).
JsonType = JSON().with_variant(JSONB(), "postgresql")


class RepositoryRow(Base, TimestampMixin):
    __tablename__ = "repositories"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(16), nullable=False)
    source_value: Mapped[str] = mapped_column(Text, nullable=False)
    default_branch: Mapped[str | None] = mapped_column(String(255))
    head_sha: Mapped[str | None] = mapped_column(String(64))
    is_shallow: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    runs: Mapped[list[AnalysisRunRow]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )
    commits: Mapped[list[CommitRow]] = relationship(
        back_populates="repository", cascade="all, delete-orphan"
    )


class AnalysisRunRow(Base, TimestampMixin):
    __tablename__ = "analysis_runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repository_id: Mapped[str] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    commit_sha: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error_message: Mapped[str | None] = mapped_column(Text)
    warnings: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)
    summary: Mapped[dict[str, object]] = mapped_column(JsonType, default=dict, nullable=False)

    repository: Mapped[RepositoryRow] = relationship(back_populates="runs")
    file_metrics: Mapped[list[FileMetricRow]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    co_changes: Mapped[list[CoChangeRow]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    risk_findings: Mapped[list[RiskFindingRow]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )
    ml_experiment: Mapped[MlExperimentRow | None] = relationship(
        back_populates="run", cascade="all, delete-orphan", uselist=False
    )
    artifacts: Mapped[list[ArtifactRow]] = relationship(
        back_populates="run", cascade="all, delete-orphan"
    )


class CommitRow(Base):
    __tablename__ = "commits"
    __table_args__ = (UniqueConstraint("repository_id", "sha", name="uq_repo_commit_sha"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repository_id: Mapped[str] = mapped_column(
        ForeignKey("repositories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sha: Mapped[str] = mapped_column(String(64), nullable=False)
    parents: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)
    author_name: Mapped[str] = mapped_column(String(255), nullable=False)
    author_email: Mapped[str] = mapped_column(String(320), nullable=False, index=True)
    author_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    committer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    committer_email: Mapped[str] = mapped_column(String(320), nullable=False)
    committer_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_merge: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    repository: Mapped[RepositoryRow] = relationship(back_populates="commits")
    changes: Mapped[list[FileChangeRow]] = relationship(
        back_populates="commit", cascade="all, delete-orphan"
    )


class FileChangeRow(Base):
    __tablename__ = "file_changes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    commit_id: Mapped[str] = mapped_column(
        ForeignKey("commits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    path: Mapped[str] = mapped_column(Text, nullable=False)
    old_path: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(24), nullable=False)
    insertions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deletions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_binary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    commit: Mapped[CommitRow] = relationship(back_populates="changes")


class FileMetricRow(Base):
    __tablename__ = "file_metrics"
    __table_args__ = (UniqueConstraint("analysis_run_id", "path", name="uq_run_file_path"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    analysis_run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    path: Mapped[str] = mapped_column(Text, nullable=False)
    change_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    insertions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    deletions: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    churn: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    unique_contributors: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_alive: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    complexity: Mapped[int | None] = mapped_column(Integer)
    function_count: Mapped[int | None] = mapped_column(Integer)
    sloc: Mapped[int | None] = mapped_column(Integer)
    fan_in: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    fan_out: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    aliases: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)

    run: Mapped[AnalysisRunRow] = relationship(back_populates="file_metrics")


class CoChangeRow(Base):
    __tablename__ = "co_changes"
    __table_args__ = (UniqueConstraint("analysis_run_id", "source", "target", name="uq_run_pair"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    analysis_run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(Text, nullable=False)
    target: Mapped[str] = mapped_column(Text, nullable=False)
    co_change_count: Mapped[int] = mapped_column(Integer, nullable=False)
    jaccard: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    first_commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)
    last_commit_sha: Mapped[str] = mapped_column(String(64), nullable=False)

    run: Mapped[AnalysisRunRow] = relationship(back_populates="co_changes")


class RiskFindingRow(Base):
    __tablename__ = "risk_findings"
    __table_args__ = (UniqueConstraint("analysis_run_id", "finding_id", name="uq_run_finding"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    analysis_run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    finding_id: Mapped[str] = mapped_column(String(512), nullable=False)
    category: Mapped[str] = mapped_column(String(48), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    target: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    formula_version: Mapped[str] = mapped_column(String(32), nullable=False)
    formula: Mapped[str] = mapped_column(Text, nullable=False)
    assumptions: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)
    metrics: Mapped[dict[str, object]] = mapped_column(JsonType, default=dict, nullable=False)
    evidence: Mapped[list[dict[str, object]]] = mapped_column(
        JsonType, default=list, nullable=False
    )
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    suggested_investigation: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    evidence_completeness: Mapped[float] = mapped_column(Float, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)

    run: Mapped[AnalysisRunRow] = relationship(back_populates="risk_findings")


class MlExperimentRow(Base, TimestampMixin):
    __tablename__ = "ml_experiments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    analysis_run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    insufficient_reason: Mapped[str | None] = mapped_column(Text)
    ml_version: Mapped[str] = mapped_column(String(32), nullable=False)
    selected_model: Mapped[str | None] = mapped_column(String(48))
    decision_threshold: Mapped[float | None] = mapped_column(Float)
    window: Mapped[dict[str, object]] = mapped_column(JsonType, default=dict, nullable=False)
    dataset: Mapped[dict[str, object]] = mapped_column(JsonType, default=dict, nullable=False)
    validation_metrics: Mapped[dict[str, object] | None] = mapped_column(JsonType)
    held_out_metrics: Mapped[dict[str, object] | None] = mapped_column(JsonType)
    baseline_held_out_metrics: Mapped[dict[str, object] | None] = mapped_column(JsonType)
    candidate_results: Mapped[list[dict[str, object]]] = mapped_column(
        JsonType, default=list, nullable=False
    )
    folds: Mapped[list[dict[str, object]]] = mapped_column(JsonType, default=list, nullable=False)
    beats_baseline: Mapped[bool | None] = mapped_column(Boolean)
    warnings: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)
    limitations: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)

    run: Mapped[AnalysisRunRow] = relationship(back_populates="ml_experiment")
    predictions: Mapped[list[MlPredictionRow]] = relationship(
        back_populates="experiment", cascade="all, delete-orphan"
    )


class MlPredictionRow(Base):
    __tablename__ = "ml_predictions"
    __table_args__ = (UniqueConstraint("experiment_id", "path", name="uq_experiment_path"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    experiment_id: Mapped[str] = mapped_column(
        ForeignKey("ml_experiments.id", ondelete="CASCADE"), nullable=False, index=True
    )
    path: Mapped[str] = mapped_column(Text, nullable=False)
    probability: Mapped[float] = mapped_column(Float, nullable=False)
    model: Mapped[str] = mapped_column(String(48), nullable=False)
    explanation_method: Mapped[str] = mapped_column(String(48), nullable=False)
    baseline_log_odds: Mapped[float] = mapped_column(Float, nullable=False)
    feature_attributions: Mapped[list[dict[str, object]]] = mapped_column(
        JsonType, default=list, nullable=False
    )
    limitations: Mapped[list[str]] = mapped_column(JsonType, default=list, nullable=False)

    experiment: Mapped[MlExperimentRow] = relationship(back_populates="predictions")


class ArtifactRow(Base, TimestampMixin):
    __tablename__ = "artifacts"
    __table_args__ = (UniqueConstraint("analysis_run_id", "kind", name="uq_run_artifact_kind"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    analysis_run_id: Mapped[str] = mapped_column(
        ForeignKey("analysis_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    kind: Mapped[str] = mapped_column(String(48), nullable=False)
    relative_path: Mapped[str] = mapped_column(Text, nullable=False)
    checksum_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    media_type: Mapped[str] = mapped_column(String(64), nullable=False)

    run: Mapped[AnalysisRunRow] = relationship(back_populates="artifacts")
