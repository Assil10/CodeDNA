"""Domain models for Git intelligence (framework-independent, serializable)."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

SourceKind = Literal["remote", "local"]


class FileChangeKind(StrEnum):
    ADDED = "added"
    MODIFIED = "modified"
    DELETED = "deleted"
    RENAMED = "renamed"
    COPIED = "copied"
    TYPE_CHANGED = "type_changed"


class RepositorySource(BaseModel):
    kind: SourceKind
    value: str = Field(min_length=1)
    branch: str | None = None


class BranchInfo(BaseModel):
    name: str
    head_sha: str
    is_remote: bool = False
    is_default: bool = False


class CommitInfo(BaseModel):
    sha: str
    parents: tuple[str, ...] = ()
    author_name: str
    author_email: str
    author_date: datetime
    committer_name: str
    committer_email: str
    commit_date: datetime
    message: str
    is_merge: bool = False


class FileChange(BaseModel):
    path: str
    old_path: str | None = None
    kind: FileChangeKind
    insertions: int = Field(default=0, ge=0)
    deletions: int = Field(default=0, ge=0)
    is_binary: bool = False


class CommitDetail(BaseModel):
    commit: CommitInfo
    changes: tuple[FileChange, ...] = ()


class CommitHistory(BaseModel):
    commits: tuple[CommitDetail, ...] = ()
    truncated: bool = False
    warnings: tuple[str, ...] = ()


class RepositoryInspection(BaseModel):
    source_label: str
    head_sha: str | None = None
    default_branch: str | None = None
    branches: tuple[BranchInfo, ...] = ()
    is_shallow: bool = False
    commit_count: int = 0
    object_size_bytes: int = 0
    warnings: tuple[str, ...] = ()


class ContributorInfo(BaseModel):
    name: str
    email: str
    commit_count: int
    first_commit: datetime
    last_commit: datetime


class TreeEntry(BaseModel):
    path: str
    blob_sha: str
    size_bytes: int = Field(ge=0)
    mode: str


class TreeSnapshot(BaseModel):
    commit_sha: str
    entries: dict[str, TreeEntry] = Field(default_factory=dict)
    truncated: bool = False
    warnings: tuple[str, ...] = ()


class LocalRepositoryImport(BaseModel):
    """Validated local path; never serialized with absolute server paths in API responses."""

    resolved_path: Path
