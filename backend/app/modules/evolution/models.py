"""Domain models for historical evolution, co-change, and leakage-safe snapshots."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class FileChurnMetrics(BaseModel):
    path: str
    canonical_path: str
    aliases: tuple[str, ...] = ()
    change_count: int = Field(ge=0)
    insertions: int = Field(ge=0)
    deletions: int = Field(ge=0)
    churn: int = Field(ge=0)
    unique_contributors: int = Field(ge=0)
    contributor_emails: tuple[str, ...] = ()
    first_commit_sha: str
    first_commit_date: datetime
    last_commit_sha: str
    last_commit_date: datetime
    created_in_sha: str | None = None
    deleted_in_sha: str | None = None
    is_alive: bool = True


class CoChangeEdge(BaseModel):
    source: str
    target: str
    co_change_count: int = Field(ge=1)
    jaccard: float = Field(ge=0, le=1)
    confidence: float = Field(ge=0, le=1)
    first_commit_sha: str
    last_commit_sha: str


class FileSnapshotStats(BaseModel):
    """Cumulative file statistics computed strictly from commits before a boundary."""

    change_count: int = Field(ge=0)
    insertions: int = Field(ge=0)
    deletions: int = Field(ge=0)
    churn: int = Field(ge=0)
    unique_contributors: int = Field(ge=0)
    is_alive: bool = True


class EvolutionSnapshot(BaseModel):
    """State of every tracked file immediately before `commit_sha`."""

    commit_sha: str
    commit_date: datetime
    files: dict[str, FileSnapshotStats] = Field(default_factory=dict)
    changed_in_commit: tuple[str, ...] = ()


class EvolutionSummary(BaseModel):
    total_commits: int = Field(ge=0)
    first_commit_date: datetime | None = None
    last_commit_date: datetime | None = None
    files_tracked: int = Field(ge=0)
    active_files: int = Field(ge=0)
    deleted_files: int = Field(ge=0)
    renames_resolved: int = Field(ge=0)
    co_change_pairs: int = Field(ge=0)
    warnings: tuple[str, ...] = ()


class EvolutionAnalysis(BaseModel):
    files: tuple[FileChurnMetrics, ...] = ()
    co_changes: tuple[CoChangeEdge, ...] = ()
    summary: EvolutionSummary
