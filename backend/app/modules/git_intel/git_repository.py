"""Safe, read-only Git repository access built on GitPython and Git plumbing."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Iterator
from datetime import datetime
from pathlib import Path

from git import Repo

from app.modules.git_intel.models import (
    BranchInfo,
    CommitDetail,
    CommitInfo,
    RepositoryInspection,
    TreeSnapshot,
)
from app.modules.git_intel.parser import parse_diff_tree_z, parse_ls_tree_z
from app.modules.git_intel.security import (
    RepositoryValidationError,
    decode_git_bytes,
    safe_tree_path,
    validate_clone_url,
    validate_local_repo_path,
)

_LOG_FORMAT = "%H%x1f%P%x1f%an%x1f%ae%x1f%aI%x1f%cn%x1f%ce%x1f%cI%x1f%B%x1e"
_SAFE_REV = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]*$")


class RepositoryAnalysisError(RuntimeError):
    """Raised when a Git operation fails or exceeds configured limits."""


def _hardened_git_env() -> dict[str, str]:
    """Ignore user/system Git config and disable prompts, hooks, and smudge filters."""
    return {
        **os.environ,
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_LFS_SKIP_SMUDGE": "1",
        "GIT_OPTIONAL_LOCKS": "0",
    }


def _dir_size_bytes(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for name in files:
            try:
                total += (Path(root) / name).stat().st_size
            except OSError:
                continue
    return total


def _safe_rev(rev: str) -> str:
    if not rev or rev.startswith("-") or ".." in rev or not _SAFE_REV.fullmatch(rev):
        raise RepositoryValidationError("Invalid Git revision or branch name")
    return rev


def _parse_log(raw: bytes) -> list[CommitInfo]:
    commits: list[CommitInfo] = []
    for record in raw.split(b"\x1e"):
        chunk = record.lstrip(b"\n")
        if not chunk:
            continue
        fields = chunk.split(b"\x1f")
        if len(fields) != 9:
            raise RepositoryAnalysisError("Unexpected git log format")
        (
            sha,
            parents_raw,
            author,
            author_email,
            author_date,
            committer,
            committer_email,
            commit_date,
            message,
        ) = fields
        try:
            parents = tuple(decode_git_bytes(p) for p in parents_raw.split() if p)
            commits.append(
                CommitInfo(
                    sha=decode_git_bytes(sha),
                    parents=parents,
                    author_name=decode_git_bytes(author)
                    .encode("utf-8", "replace")
                    .decode("utf-8", "replace"),
                    author_email=decode_git_bytes(author_email)
                    .encode("utf-8", "replace")
                    .decode("utf-8", "replace"),
                    author_date=datetime.fromisoformat(decode_git_bytes(author_date)),
                    committer_name=decode_git_bytes(committer)
                    .encode("utf-8", "replace")
                    .decode("utf-8", "replace"),
                    committer_email=decode_git_bytes(committer_email)
                    .encode("utf-8", "replace")
                    .decode("utf-8", "replace"),
                    commit_date=datetime.fromisoformat(decode_git_bytes(commit_date)),
                    message=decode_git_bytes(message).strip(),
                    is_merge=len(parents) > 1,
                )
            )
        except ValueError as exc:
            raise RepositoryAnalysisError("Malformed commit metadata from Git") from exc
    return commits


class GitRepository:
    """Context-managed handle for read-only analysis of a Git object database.

    Remote clones use `--no-checkout`: no repository-controlled files are written
    to the worktree and no smudge filters or hooks execute. Historical file
    contents are read directly from blob objects on demand.
    """

    def __init__(self, repo: Repo, source_label: str, cleanup_path: Path | None = None) -> None:
        self._repo = repo
        self.source_label = source_label
        self._cleanup_path = cleanup_path
        self._env = _hardened_git_env()

    @classmethod
    def clone(
        cls,
        url: str,
        destination: Path,
        *,
        allowed_hosts: tuple[str, ...],
        timeout_seconds: int,
        max_size_mb: int,
    ) -> GitRepository:
        validated = validate_clone_url(url, allowed_hosts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if destination.exists():
            raise RepositoryValidationError("Clone destination already exists")

        cmd = [
            "git",
            "-c",
            "protocol.allow=never",
            "-c",
            "protocol.https.allow=always",
            "-c",
            "protocol.ssh.allow=always",
            "clone",
            "--no-checkout",
            "--",
            validated,
            str(destination),
        ]
        try:
            subprocess.run(
                cmd,
                capture_output=True,
                check=True,
                timeout=timeout_seconds,
                env=_hardened_git_env(),
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            shutil.rmtree(destination, ignore_errors=True)
            raise RepositoryAnalysisError(f"Git clone failed: {type(exc).__name__}") from exc

        try:
            if _dir_size_bytes(destination / ".git") > max_size_mb * 1024 * 1024:
                raise RepositoryAnalysisError("Cloned repository exceeds configured size limit")
            repo = Repo(str(destination))
            return cls(repo, source_label=validated, cleanup_path=destination)
        except Exception:
            shutil.rmtree(destination, ignore_errors=True)
            raise

    @classmethod
    def open_local(cls, path: str | Path, allowed_root: Path) -> GitRepository:
        resolved = validate_local_repo_path(path, allowed_root)
        repo = Repo(str(resolved))
        return cls(repo, source_label=resolved.name)

    @property
    def git_dir(self) -> Path:
        return Path(self._repo.git_dir)

    def _run_git(self, args: list[str], timeout: int = 120) -> bytes:
        cmd = ["git", "--git-dir", str(self.git_dir), *args]
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                check=True,
                timeout=timeout,
                env=self._env,
            )
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise RepositoryAnalysisError(f"Git command failed: {args[0]}") from exc
        return result.stdout

    def inspect(self) -> RepositoryInspection:
        warnings: list[str] = []
        is_shallow = self._run_git(["rev-parse", "--is-shallow-repository"]).strip() == b"true"
        if is_shallow:
            warnings.append(
                "Repository is shallow; history before the shallow boundary is unavailable."
            )

        branch_lines = self._run_git(
            [
                "for-each-ref",
                "--format=%(refname)%09%(objectname)",
                "refs/heads",
                "refs/remotes",
            ]
        ).splitlines()
        branches: list[BranchInfo] = []
        for line in branch_lines:
            ref, _, sha = line.partition(b"\t")
            ref_name = decode_git_bytes(ref)
            is_remote = ref_name.startswith("refs/remotes/")
            name = ref_name.removeprefix("refs/remotes/").removeprefix("refs/heads/")
            if name.endswith("/HEAD"):
                continue
            branches.append(
                BranchInfo(name=name, head_sha=decode_git_bytes(sha), is_remote=is_remote)
            )

        default_branch: str | None = None
        try:
            symbolic = decode_git_bytes(
                self._run_git(["symbolic-ref", "refs/remotes/origin/HEAD"]).strip()
            )
            default_branch = symbolic.removeprefix("refs/remotes/origin/")
        except RepositoryAnalysisError:
            try:
                default_branch = decode_git_bytes(
                    self._run_git(["symbolic-ref", "--short", "HEAD"]).strip()
                )
            except RepositoryAnalysisError:
                warnings.append("HEAD is detached; default branch could not be determined.")

        head_sha: str | None = None
        commit_count = 0
        try:
            head_sha = decode_git_bytes(self._run_git(["rev-parse", "HEAD"]).strip())
            commit_count = int(self._run_git(["rev-list", "--count", "HEAD"]).strip())
        except RepositoryAnalysisError:
            warnings.append("Repository HEAD has no commits.")

        for branch in branches:
            if branch.name == default_branch and not branch.is_remote:
                branch.is_default = True

        return RepositoryInspection(
            source_label=self.source_label,
            head_sha=head_sha,
            default_branch=default_branch,
            branches=tuple(branches),
            is_shallow=is_shallow,
            commit_count=commit_count,
            object_size_bytes=_dir_size_bytes(self.git_dir),
            warnings=tuple(warnings),
        )

    def iter_commits(
        self,
        *,
        branch: str | None = None,
        max_count: int | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        stop_at: str | None = None,
    ) -> Iterator[CommitInfo]:
        """Yield commits newest-first using author timestamps for chronological analysis."""
        try:
            self._run_git(["rev-parse", "--verify", _safe_rev(branch or "HEAD") + "^{commit}"])
        except RepositoryAnalysisError:
            return
        args = ["log", f"--format={_LOG_FORMAT}"]
        if max_count is not None:
            if max_count < 1:
                raise RepositoryValidationError("max_count must be positive")
            args.append(f"--max-count={max_count}")
        if since is not None:
            args.append(f"--since={since.isoformat()}")
        if until is not None:
            args.append(f"--until={until.isoformat()}")
        args.append(_safe_rev(branch or "HEAD"))
        for commit in _parse_log(self._run_git(args)):
            if stop_at is not None and commit.sha == stop_at:
                return
            yield commit

    def commit_detail(self, commit: CommitInfo) -> CommitDetail:
        """Extract changed paths, change kinds, and line counts relative to the first parent."""
        args = ["diff-tree", "-r", "-M", "--raw", "--numstat", "--no-commit-id", "-z"]
        if commit.parents:
            args.append(commit.parents[0])
        else:
            args.append("--root")
        args.append(commit.sha)
        changes = parse_diff_tree_z(self._run_git(args))
        return CommitDetail(commit=commit, changes=tuple(changes))

    def list_files(self, commit_sha: str, *, max_files: int | None = None) -> TreeSnapshot:
        """List files at a historical commit without checking out the tree."""
        sha = _safe_rev(commit_sha)
        raw = self._run_git(["ls-tree", "-r", "-l", "-z", "--full-tree", sha])
        entries = parse_ls_tree_z(raw)
        truncated = max_files is not None and len(entries) > max_files
        if truncated:
            entries = entries[:max_files]
        warnings = ("File list truncated by configured limit.",) if truncated else ()
        return TreeSnapshot(
            commit_sha=sha,
            entries={entry.path: entry for entry in entries},
            truncated=truncated,
            warnings=warnings,
        )

    def read_text(
        self,
        commit_sha: str,
        path: str,
        *,
        max_bytes: int = 2 * 1024 * 1024,
    ) -> str | None:
        """Read a historical blob as UTF-8 text; return None for binary/symlink entries."""
        sha = _safe_rev(commit_sha)
        rel_path = safe_tree_path(path)
        entry = self.list_files(sha).entries.get(str(rel_path))
        if entry is None or entry.mode in ("120000", "160000"):
            return None
        raw = self._run_git(["cat-file", "blob", f"{sha}:{rel_path}"])
        if len(raw) > max_bytes:
            raise RepositoryAnalysisError("File exceeds configured read size limit")
        if b"\x00" in raw:
            return None
        return decode_git_bytes(raw)

    def close(self) -> None:
        self._repo.close()
        if self._cleanup_path is not None and self._cleanup_path.exists():
            shutil.rmtree(self._cleanup_path, ignore_errors=True)
            self._cleanup_path = None

    def __enter__(self) -> GitRepository:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
