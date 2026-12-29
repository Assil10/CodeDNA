"""Helpers for creating deterministic local Git repositories in integration tests."""

from __future__ import annotations

import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path


def run_git(repo: Path, *args: str, env: dict[str, str] | None = None) -> str:
    """Run a Git command in a test fixture repository (never used in production code)."""
    result = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=True,
        env=env or os.environ.copy(),
    )
    return result.stdout.strip()


def commit_env(name: str, email: str, when: datetime) -> dict[str, str]:
    iso = when.astimezone(UTC).isoformat()
    return {
        **os.environ,
        "GIT_AUTHOR_NAME": name,
        "GIT_AUTHOR_EMAIL": email,
        "GIT_AUTHOR_DATE": iso,
        "GIT_COMMITTER_NAME": name,
        "GIT_COMMITTER_EMAIL": email,
        "GIT_COMMITTER_DATE": iso,
    }


def run_git_in(cwd: Path, *args: str) -> str:
    """Run a Git command with `cwd` as the working directory."""
    result = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
        env=os.environ.copy(),
    )
    return result.stdout.strip()


def init_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    run_git(path, "init", "-q", "-b", "main")
    run_git(path, "config", "user.name", "Test Author")
    run_git(path, "config", "user.email", "author@example.com")
    return path


def write_file(repo: Path, relative: str, content: str | bytes) -> None:
    target = repo / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        target.write_bytes(content)
    else:
        target.write_text(content, encoding="utf-8")


def build_sample_repository(root: Path) -> Path:
    """Create a multi-commit repository with adds, edits, renames, deletes, binary, and merge."""
    repo = init_repo(root / "sample")

    write_file(repo, "pkg/a.py", "l1\nl2\nl3\n")
    write_file(repo, "pkg/old name.py", "x1\nx2\n")
    run_git(repo, "add", ".")
    run_git(
        repo,
        "commit",
        "-qm",
        "initial commit",
        env=commit_env("Alice", "alice@example.com", datetime(2025, 1, 1, 10, tzinfo=UTC)),
    )

    # Modify + rename (including a space in the path) + unicode filename.
    write_file(repo, "pkg/a.py", "l1\nchanged\nl3\nl4\n")
    run_git(repo, "mv", "pkg/old name.py", "pkg/new name.py")
    write_file(repo, "pkg/café.py", "print('café')\n")
    run_git(repo, "add", ".")
    run_git(
        repo,
        "commit",
        "-qm",
        "modify and rename",
        env=commit_env("Bob", "bob@example.com", datetime(2025, 1, 2, 10, tzinfo=UTC)),
    )

    # Delete + binary file.
    run_git(repo, "rm", "-q", "pkg/a.py")
    write_file(repo, "assets/blob.bin", bytes(range(16)))
    run_git(repo, "add", ".")
    run_git(
        repo,
        "commit",
        "-qm",
        "delete and add binary",
        env=commit_env("Alice", "alice@example.com", datetime(2025, 1, 3, 10, tzinfo=UTC)),
    )

    # Feature branch commit and merge back onto main.
    run_git(repo, "checkout", "-q", "-b", "feature")
    write_file(repo, "pkg/feature.py", "feature = True\n")
    run_git(repo, "add", ".")
    run_git(
        repo,
        "commit",
        "-qm",
        "feature work",
        env=commit_env("Carol", "carol@example.com", datetime(2025, 1, 4, 10, tzinfo=UTC)),
    )
    run_git(repo, "checkout", "-q", "main")
    run_git(
        repo,
        "merge",
        "--no-ff",
        "-q",
        "-m",
        "merge feature",
        "feature",
        env=commit_env("Bob", "bob@example.com", datetime(2025, 1, 5, 10, tzinfo=UTC)),
    )
    return repo


def build_history_repository(
    root: Path, *, commits: int = 30, files: int = 8, seed: int = 11
) -> Path:
    """Create a deterministic multi-author repository with enough history for ML backtesting."""
    import random

    repo = init_repo(root)
    rng = random.Random(seed)
    paths = [f"pkg/mod{i:02d}.py" for i in range(files)]
    base = datetime(2025, 1, 1, 10, tzinfo=UTC)
    authors = [
        ("Alice", "alice@example.com"),
        ("Bob", "bob@example.com"),
        ("Carol", "carol@example.com"),
    ]

    for i, path in enumerate(paths):
        write_file(
            repo,
            path,
            f"from pkg.mod{(i + 1) % files:02d} import value\nvalue = {i}\n"
            + "".join(f"def f_{j}(x):\n    if x == {j}:\n        return x\n" for j in range(3)),
        )
    run_git(repo, "add", ".")
    name, email = authors[0]
    run_git(
        repo,
        "commit",
        "-qm",
        "initial commit",
        env=commit_env(name, email, base),
    )

    for step in range(commits):
        touched = [p for p in paths if rng.random() < (0.6 - 0.03 * paths.index(p))]
        for path in touched:
            index = paths.index(path)
            next_module = (index + 1) % files
            write_file(
                repo,
                path,
                f"from pkg.mod{next_module:02d} import value\n"
                f"value = {step}\n"
                + "".join(
                    f"def f_{j}(x):\n    if x == {j} or x == {step}:\n        return x + {step}\n"
                    for j in range(3 + step % 3)
                ),
            )
        run_git(repo, "add", ".")
        name, email = authors[step % len(authors)]
        run_git(
            repo,
            "commit",
            "-qm",
            f"change {step}",
            env=commit_env(name, email, base.replace(day=1 + step)),
        )
    return repo
