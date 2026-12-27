"""Module A — Git repository intelligence."""

from app.modules.git_intel.models import (
    BranchInfo,
    CommitDetail,
    CommitHistory,
    CommitInfo,
    ContributorInfo,
    FileChange,
    FileChangeKind,
    RepositoryInspection,
    RepositorySource,
    TreeEntry,
    TreeSnapshot,
)
from app.modules.git_intel.security import RepositoryValidationError
from app.modules.git_intel.service import GitIntelligenceService

__all__ = [
    "BranchInfo",
    "CommitDetail",
    "CommitHistory",
    "CommitInfo",
    "ContributorInfo",
    "FileChange",
    "FileChangeKind",
    "GitIntelligenceService",
    "RepositoryInspection",
    "RepositorySource",
    "RepositoryValidationError",
    "TreeEntry",
    "TreeSnapshot",
]
