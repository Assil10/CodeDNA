"""Orchestration layer for Git repository intelligence."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from app.core.config import Settings
from app.modules.git_intel.git_repository import GitRepository, RepositoryAnalysisError
from app.modules.git_intel.models import (
    CommitDetail,
    CommitHistory,
    ContributorInfo,
    FileChangeKind,
    RepositoryInspection,
    RepositorySource,
)


class GitIntelligenceService:
    """Validated repository opening and history extraction with configured limits."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    def open_repository(
        self,
        source: RepositorySource,
        workspace: Path | None = None,
    ) -> GitRepository:
        """Open a local repository or clone a remote one into an isolated workspace."""
        root = Path(self._settings.clone_root)
        if source.kind == "local":
            return GitRepository.open_local(source.value, root)
        destination = (workspace or root) / f"clone-{uuid4().hex}"
        return GitRepository.clone(
            source.value,
            destination,
            allowed_hosts=self._settings.allowed_clone_hosts,
            timeout_seconds=self._settings.clone_timeout_seconds,
            max_size_mb=self._settings.max_repo_size_mb,
        )

    def inspect(self, repository: GitRepository) -> RepositoryInspection:
        return repository.inspect()

    def extract_history(
        self,
        repository: GitRepository,
        *,
        branch: str | None = None,
        max_commits: int | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        stop_at: str | None = None,
    ) -> CommitHistory:
        """Extract commit metadata and file changes in reverse chronological order."""
        limit = min(
            max_commits or self._settings.max_commits_per_analysis,
            self._settings.max_commits_per_analysis,
        )
        warnings: list[str] = []
        if repository.inspect().is_shallow:
            warnings.append(
                "Shallow repository: history is incomplete before the shallow boundary."
            )

        details: list[CommitDetail] = []
        truncated = False
        for index, commit in enumerate(
            repository.iter_commits(
                branch=branch,
                max_count=limit + 1,
                since=since,
                until=until,
                stop_at=stop_at,
            )
        ):
            if index >= limit:
                truncated = True
                break
            try:
                details.append(repository.commit_detail(commit))
            except RepositoryAnalysisError:
                warnings.append(f"Could not extract file changes for commit {commit.sha[:12]}.")
                details.append(CommitDetail(commit=commit))
        return CommitHistory(commits=tuple(details), truncated=truncated, warnings=tuple(warnings))

    def incremental_history(
        self,
        repository: GitRepository,
        known_shas: Iterable[str],
        *,
        branch: str | None = None,
    ) -> CommitHistory:
        """Extract only commits added after the newest previously analyzed commit."""
        known = set(known_shas)
        details: list[CommitDetail] = []
        for commit in repository.iter_commits(
            branch=branch,
            max_count=self._settings.max_commits_per_analysis,
        ):
            if commit.sha in known:
                break
            details.append(repository.commit_detail(commit))
        return CommitHistory(commits=tuple(details), truncated=False, warnings=())

    @staticmethod
    def contributors(history: CommitHistory) -> list[ContributorInfo]:
        """Aggregate contributors by normalized email address."""
        grouped: dict[str, list[CommitDetail]] = defaultdict(list)
        for detail in history.commits:
            grouped[detail.commit.author_email.strip().lower()].append(detail)

        contributors: list[ContributorInfo] = []
        for email, items in grouped.items():
            dates = [item.commit.author_date for item in items]
            contributors.append(
                ContributorInfo(
                    name=items[-1].commit.author_name,
                    email=email,
                    commit_count=len(items),
                    first_commit=min(dates),
                    last_commit=max(dates),
                )
            )
        return sorted(contributors, key=lambda c: (-c.commit_count, c.email))

    @staticmethod
    def commit_frequency(history: CommitHistory, granularity: str = "day") -> dict[str, int]:
        """Count commits per UTC day or month using author timestamps."""
        if granularity not in ("day", "month"):
            raise ValueError("granularity must be 'day' or 'month'")
        fmt = "%Y-%m-%d" if granularity == "day" else "%Y-%m"
        counts: Counter[str] = Counter(
            detail.commit.author_date.astimezone(UTC).strftime(fmt) for detail in history.commits
        )
        return dict(sorted(counts.items()))

    @staticmethod
    def change_frequency(history: CommitHistory) -> dict[str, int]:
        """Count how often each path appears in a commit (renames attributed to new path)."""
        counts: Counter[str] = Counter()
        for detail in history.commits:
            seen: set[str] = set()
            for change in detail.changes:
                path = (
                    change.old_path
                    if change.kind == FileChangeKind.DELETED and change.old_path
                    else change.path
                )
                seen.add(path)
            for path in seen:
                counts[path] += 1
        return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))
