"""Rename-aware historical churn, co-change, and leakage-safe snapshot generation."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from heapq import heapify, heappop, heappush
from itertools import combinations

from app.modules.evolution.models import (
    CoChangeEdge,
    EvolutionAnalysis,
    EvolutionSnapshot,
    EvolutionSummary,
    FileChurnMetrics,
    FileSnapshotStats,
)
from app.modules.git_intel.models import CommitDetail, CommitHistory, FileChangeKind


@dataclass
class _FileState:
    canonical_path: str
    aliases: set[str] = field(default_factory=set)
    change_count: int = 0
    insertions: int = 0
    deletions: int = 0
    contributors: set[str] = field(default_factory=set)
    first_commit_sha: str = ""
    first_commit_date: datetime | None = None
    last_commit_sha: str = ""
    last_commit_date: datetime | None = None
    created_in_sha: str | None = None
    deleted_in_sha: str | None = None
    is_alive: bool = True

    @property
    def churn(self) -> int:
        return self.insertions + self.deletions


@dataclass
class _CommitDelta:
    canonical_path: str
    insertions: int
    deletions: int
    is_added: bool
    is_deleted: bool


@dataclass
class _PairState:
    count: int = 0
    first_sha: str = ""
    last_sha: str = ""


class _EvolutionState:
    """Mutable accumulator shared by aggregate analysis and incremental snapshots."""

    def __init__(self) -> None:
        self.states: dict[str, _FileState] = {}
        self.alias_to_canonical: dict[str, str] = {}
        self.pairs: dict[tuple[str, str], _PairState] = {}
        self.renames_resolved: int = 0

    def canonical(self, path: str) -> str:
        return self.alias_to_canonical.get(path, path)

    def _state_for(self, canonical_path: str, commit: CommitDetail) -> _FileState:
        state = self.states.get(canonical_path)
        if state is None:
            state = _FileState(
                canonical_path=canonical_path,
                aliases={canonical_path},
                first_commit_sha=commit.commit.sha,
                first_commit_date=commit.commit.author_date,
                created_in_sha=commit.commit.sha,
            )
            self.states[canonical_path] = state
            self.alias_to_canonical[canonical_path] = canonical_path
        return state

    def _remap_pair_keys(self, old_path: str, new_path: str) -> None:
        """Keep historical co-change pairs attached to a file's canonical identity."""
        remapped: dict[tuple[str, str], _PairState] = {}
        for (left, right), pair in self.pairs.items():
            updated_left = new_path if left == old_path else left
            updated_right = new_path if right == old_path else right
            key = (min(updated_left, updated_right), max(updated_left, updated_right))
            existing = remapped.get(key)
            if existing is None:
                remapped[key] = _PairState(
                    count=pair.count, first_sha=pair.first_sha, last_sha=pair.last_sha
                )
            else:
                existing.count += pair.count
                existing.last_sha = pair.last_sha
        self.pairs = remapped

    def preview_changed_paths(
        self, commit: CommitDetail, *, max_files_per_commit: int
    ) -> tuple[str, ...]:
        """Resolve canonical paths for a commit without mutating accumulated state."""
        renamed: dict[str, str] = {}
        for change in commit.changes:
            if change.kind == FileChangeKind.RENAMED and change.old_path:
                source = renamed.get(change.old_path, self.canonical(change.old_path))
                renamed[change.old_path] = change.path
                renamed[change.path] = change.path
                renamed[source] = change.path
        paths: set[str] = set()
        for change in commit.changes:
            if change.kind == FileChangeKind.RENAMED and change.old_path:
                paths.add(renamed.get(change.old_path, change.path))
            else:
                raw_path = (
                    change.old_path
                    if change.kind == FileChangeKind.DELETED and change.old_path
                    else change.path
                )
                paths.add(renamed.get(raw_path, self.canonical(raw_path)))
        return tuple(sorted(paths)[:max_files_per_commit])

    def apply_commit(
        self,
        commit: CommitDetail,
        *,
        max_files_per_commit: int,
        max_co_change_pairs: int,
        warnings: list[str],
    ) -> list[_CommitDelta]:
        """Apply one commit and return per-file deltas keyed by canonical path."""
        deltas: dict[str, _CommitDelta] = {}
        # Rename chaining must run in commit order before other changes in the same commit.
        ordered_changes = sorted(
            commit.changes,
            key=lambda change: 0 if change.kind == FileChangeKind.RENAMED else 1,
        )

        for change in ordered_changes:
            if change.kind == FileChangeKind.RENAMED and change.old_path:
                old_canonical = self.canonical(change.old_path)
                new_path = change.path
                old_state = self.states.get(old_canonical)
                if old_state is not None:
                    for alias in list(self.alias_to_canonical):
                        if self.alias_to_canonical[alias] == old_canonical:
                            self.alias_to_canonical[alias] = new_path
                    old_state.canonical_path = new_path
                    old_state.aliases.update({change.old_path, new_path})
                    self.states.pop(old_canonical, None)
                    self.states[new_path] = old_state
                    self._remap_pair_keys(old_canonical, new_path)
                    self.renames_resolved += 1
                self.alias_to_canonical[change.old_path] = new_path
                self.alias_to_canonical[new_path] = new_path
                canonical = new_path
                is_added = False
                is_deleted = False
            else:
                raw_path = (
                    change.old_path
                    if change.kind == FileChangeKind.DELETED and change.old_path
                    else change.path
                )
                canonical = self.canonical(raw_path)
                is_added = change.kind == FileChangeKind.ADDED
                is_deleted = change.kind == FileChangeKind.DELETED

            state = self._state_for(canonical, commit)
            state.aliases.add(change.path)
            state.aliases.add(canonical)
            if is_deleted:
                state.is_alive = False
                state.deleted_in_sha = commit.commit.sha
            else:
                state.is_alive = True
                state.deleted_in_sha = None

            existing = deltas.get(canonical)
            if existing is None:
                deltas[canonical] = _CommitDelta(
                    canonical_path=canonical,
                    insertions=0 if change.is_binary else change.insertions,
                    deletions=0 if change.is_binary else change.deletions,
                    is_added=is_added,
                    is_deleted=is_deleted,
                )
            else:
                if not change.is_binary:
                    existing.insertions += change.insertions
                    existing.deletions += change.deletions
                existing.is_added = existing.is_added or is_added
                existing.is_deleted = existing.is_deleted or is_deleted

        changed = sorted(deltas.values(), key=lambda delta: delta.canonical_path)
        if len(changed) > max_files_per_commit:
            warnings.append(
                f"Commit {commit.commit.sha[:12]} touched {len(changed)} files; co-change pairs "
                f"were limited to the first {max_files_per_commit} paths."
            )
            changed = changed[:max_files_per_commit]

        contributor = commit.commit.author_email.strip().lower()
        for delta in changed:
            state = self._state_for(delta.canonical_path, commit)
            state.change_count += 1
            state.insertions += delta.insertions
            state.deletions += delta.deletions
            state.contributors.add(contributor)
            state.last_commit_sha = commit.commit.sha
            state.last_commit_date = commit.commit.author_date

        for left, right in combinations([delta.canonical_path for delta in changed], 2):
            key = (left, right)
            pair = self.pairs.get(key)
            if pair is None:
                if len(self.pairs) >= max_co_change_pairs:
                    warnings.append(
                        f"Co-change pair limit ({max_co_change_pairs}) reached; "
                        "additional pairs were omitted."
                    )
                    break
                pair = _PairState(first_sha=commit.commit.sha, last_sha=commit.commit.sha)
                self.pairs[key] = pair
            pair.count += 1
            pair.last_sha = commit.commit.sha

        return changed


def _chronological(history: CommitHistory) -> list[CommitDetail]:
    """Order commits oldest-first by author date, respecting parent-before-child causality.

    Git timestamps have one-second resolution, so fast successive commits often share an
    identical `author_date`. Sorting by SHA alone could then place a child before its parent
    and corrupt cumulative snapshots. Kahn's algorithm with a `(author_date, sha)` min-heap
    preserves date ordering whenever distinct while guaranteeing topological order on ties.
    Shallow or alien-parent histories append any unresolved commits in deterministic order.
    """
    by_sha = {item.commit.sha: item for item in history.commits}
    children: dict[str, list[str]] = defaultdict(list)
    in_degree: dict[str, int] = {}
    for sha, detail in by_sha.items():
        present_parents = {p for p in detail.commit.parents if p in by_sha and p != sha}
        in_degree[sha] = len(present_parents)
        for parent in present_parents:
            children[parent].append(sha)

    def priority(sha: str) -> tuple[datetime, str]:
        return (by_sha[sha].commit.author_date, sha)

    ready = [priority(sha) for sha, degree in in_degree.items() if degree == 0]
    heapify(ready)
    ordered: list[CommitDetail] = []
    seen: set[str] = set()
    while ready:
        _, sha = heappop(ready)
        seen.add(sha)
        ordered.append(by_sha[sha])
        for child in children[sha]:
            in_degree[child] -= 1
            if in_degree[child] == 0:
                heappush(ready, priority(child))

    unresolved = sorted(
        (by_sha[sha] for sha in by_sha if sha not in seen),
        key=lambda item: (item.commit.author_date, item.commit.sha),
    )
    return [*ordered, *unresolved]


class EvolutionEngine:
    """Reconstruct historical change patterns from lossless Git commit details."""

    def __init__(
        self,
        *,
        max_files_per_commit: int = 50,
        max_co_change_pairs: int = 10_000,
    ) -> None:
        if max_files_per_commit < 2 or max_co_change_pairs < 1:
            raise ValueError("Invalid evolution analysis limits")
        self._max_files_per_commit = max_files_per_commit
        self._max_co_change_pairs = max_co_change_pairs

    def analyze(self, history: CommitHistory) -> EvolutionAnalysis:
        """Aggregate rename-aware churn and temporal co-change coupling."""
        warnings = list(history.warnings)
        if history.truncated:
            warnings.append(
                "Commit history was truncated; evolution metrics cover only the retained commits."
            )
        state = _EvolutionState()
        chronological = _chronological(history)
        for commit in chronological:
            state.apply_commit(
                commit,
                max_files_per_commit=self._max_files_per_commit,
                max_co_change_pairs=self._max_co_change_pairs,
                warnings=warnings,
            )

        fallback_date = max(
            (item.commit.author_date for item in chronological),
            default=datetime.min.replace(tzinfo=UTC),
        )
        files = tuple(
            FileChurnMetrics(
                path=item.canonical_path,
                canonical_path=item.canonical_path,
                aliases=tuple(sorted(item.aliases)),
                change_count=item.change_count,
                insertions=item.insertions,
                deletions=item.deletions,
                churn=item.churn,
                unique_contributors=len(item.contributors),
                contributor_emails=tuple(sorted(item.contributors)),
                first_commit_sha=item.first_commit_sha,
                first_commit_date=item.first_commit_date or fallback_date,
                last_commit_sha=item.last_commit_sha,
                last_commit_date=item.last_commit_date or item.first_commit_date or fallback_date,
                created_in_sha=item.created_in_sha,
                deleted_in_sha=item.deleted_in_sha,
                is_alive=item.is_alive,
            )
            for item in sorted(state.states.values(), key=lambda entry: entry.canonical_path)
            if chronological
        )

        co_changes: list[CoChangeEdge] = []
        for (source, target), pair in sorted(state.pairs.items()):
            count_a = state.states[source].change_count
            count_b = state.states[target].change_count
            union = count_a + count_b - pair.count
            co_changes.append(
                CoChangeEdge(
                    source=source,
                    target=target,
                    co_change_count=pair.count,
                    jaccard=pair.count / union if union > 0 else 0.0,
                    confidence=pair.count / min(count_a, count_b) if min(count_a, count_b) else 0.0,
                    first_commit_sha=pair.first_sha,
                    last_commit_sha=pair.last_sha,
                )
            )
        co_changes.sort(key=lambda edge: (-edge.co_change_count, edge.source, edge.target))

        dates = [item.commit.author_date for item in chronological]
        summary = EvolutionSummary(
            total_commits=len(chronological),
            first_commit_date=min(dates) if dates else None,
            last_commit_date=max(dates) if dates else None,
            files_tracked=len(files),
            active_files=sum(1 for item in files if item.is_alive),
            deleted_files=sum(1 for item in files if not item.is_alive),
            renames_resolved=state.renames_resolved,
            co_change_pairs=len(co_changes),
            warnings=tuple(warnings),
        )
        return EvolutionAnalysis(files=files, co_changes=tuple(co_changes), summary=summary)

    def iter_snapshots(self, history: CommitHistory) -> Iterator[EvolutionSnapshot]:
        """Yield cumulative file state strictly before each commit (no temporal leakage).

        `files` contains only statistics derived from earlier commits; `changed_in_commit`
        lists canonical paths touched by the upcoming commit for use as a future label.
        """
        state = _EvolutionState()
        for commit in _chronological(history):
            # Preview uses the state before this commit; no current or future data leaks.
            changed = state.preview_changed_paths(
                commit, max_files_per_commit=self._max_files_per_commit
            )
            yield EvolutionSnapshot(
                commit_sha=commit.commit.sha,
                commit_date=commit.commit.author_date,
                files={
                    path: FileSnapshotStats(
                        change_count=item.change_count,
                        insertions=item.insertions,
                        deletions=item.deletions,
                        churn=item.churn,
                        unique_contributors=len(item.contributors),
                        is_alive=item.is_alive,
                    )
                    for path, item in sorted(state.states.items())
                },
                changed_in_commit=changed,
            )
            state.apply_commit(
                commit,
                max_files_per_commit=self._max_files_per_commit,
                max_co_change_pairs=self._max_co_change_pairs,
                warnings=[],
            )

    def head_snapshot(self, history: CommitHistory) -> EvolutionSnapshot:
        """Return cumulative file state after the final commit, for current-state inference.

        `changed_in_commit` is empty because there is no known next commit to label.
        """
        state = _EvolutionState()
        chronological = _chronological(history)
        for commit in chronological:
            state.apply_commit(
                commit,
                max_files_per_commit=self._max_files_per_commit,
                max_co_change_pairs=self._max_co_change_pairs,
                warnings=[],
            )
        last = chronological[-1].commit if chronological else None
        return EvolutionSnapshot(
            commit_sha=last.sha if last else "",
            commit_date=last.author_date if last else datetime.min.replace(tzinfo=UTC),
            files={
                path: FileSnapshotStats(
                    change_count=item.change_count,
                    insertions=item.insertions,
                    deletions=item.deletions,
                    churn=item.churn,
                    unique_contributors=len(item.contributors),
                    is_alive=item.is_alive,
                )
                for path, item in sorted(state.states.items())
            },
            changed_in_commit=(),
        )
