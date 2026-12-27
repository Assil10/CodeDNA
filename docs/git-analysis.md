# Git Analysis (Module A)

## Problem it solves

Every downstream CodeDNA module needs trustworthy, reproducible facts about repository history:
which commits exist, which files changed, where renames and deletions occurred, who contributed,
and what the tree looked like at any commit. Conventional `git log --stat` output is lossy for
filenames with spaces/unicode, merge commits, binary files, and renames.

## How it works internally

```
RepositorySource (remote/local)
        │  validate_clone_url / validate_local_repo_path
        ▼
GitRepository.clone(--no-checkout) | GitRepository.open_local
        │  git plumbing via --git-dir (no working-tree checkout)
        ├── inspect()        → branches, HEAD, shallow flag, size, warnings
        ├── iter_commits()   → git log custom NUL/unit-separated format
        ├── commit_detail()  → git diff-tree --raw --numstat -M -z
        ├── list_files()     → git ls-tree -r -l -z --full-tree
        └── read_text()      → git cat-file blob <sha>:<path>
        │
        ▼
GitIntelligenceService → history, contributors, frequencies, incremental extraction
```

## Algorithms and parsing decisions

1. **Lossless diff parsing.** `git diff-tree -r -M --raw --numstat --no-commit-id -z` emits two
   concatenated NUL-delimited sections:
   - raw records (`:oldmode newmode oldsha newsha STATUS\0path\0` or
     `... R085\0old\0new\0`) giving exact change kinds (`A/M/D/R/C/T`);
   - numstat records (`added\tdeleted\tpath\0`, or `added\tdeleted\t\0old\0new\0`
     for renames, `-\t-\tpath\0` for binaries) giving line counts.
   Parsing raw bytes avoids GitPython's path decoding issues and preserves unicode/space paths.
2. **First-parent semantics for merges.** Merge commits are diffed against their first parent
   (`diff-tree <parent> <sha>`), so changes introduced by a merge are attributed once rather than
   duplicated across both parents. `CommitInfo.is_merge` is retained for provenance.
3. **Author timestamps for evolution.** Chronological analyses use `author_date` (`%aI`);
   `commit_date` is preserved for audit. Commit frequency is aggregated in UTC day/month buckets.
4. **Incremental reanalysis.** `incremental_history(known_shas)` walks newest-first and stops at
   the first previously analyzed SHA, avoiding re-parsing unchanged history while still detecting
   branch divergence via SHA set intersection.

## Security and robustness decisions

- Only `https://` and `git@host:path` URLs whose host is in `CODENA_ALLOWED_CLONE_HOSTS` are
  accepted. Credentials, `file://`, query strings, option injection (`-c ...`), and `..` path
  traversal are rejected.
- Remote clones use `--no-checkout`, `protocol.allow=never` with only https/ssh enabled,
  `GIT_CONFIG_NOSYSTEM=1`, `GIT_CONFIG_GLOBAL=/dev/null`, `GIT_LFS_SKIP_SMUDGE=1`, and
  `GIT_TERMINAL_PROMPT=0`. No repository-controlled files are checked out and no hooks, smudge
  filters, or scripts execute.
- Local imports are confined to `CODENA_CLONE_ROOT` after symlink resolution.
- Clone timeout, object size, commit count, file count, and blob read size are configurable limits.
- Shallow repositories, empty repositories, detached HEADs, binary files, and malformed commit
  metadata produce explicit warnings instead of silent failure or fabricated history.

## How to test it

```powershell
Push-Location backend
.\.venv\Scripts\python -m pytest -q tests/test_git_security.py tests/test_git_numstat.py tests/test_git_intelligence.py
Pop-Location
```

Integration tests build deterministic local repositories with fixed author dates covering adds,
modifications, renames with spaces/unicode, deletions, binaries, feature branches, merges, shallow
clones, empty repositories, path escapes, and configured limits.

## What to understand before an interview

- **Why `--no-checkout`?** Git clone normally writes files and can invoke clean/smudge filters
  declared in `.gitattributes` — arbitrary code execution from untrusted input. Reading objects
  via `--git-dir` gives full historical access with a much smaller attack surface.
- **Why `-z` with raw bytes?** Git quotes/escapes paths by default; `-z` disables quoting and
  NUL-delimits records, so paths with spaces, newlines, or unicode stay exact.
- **Why first-parent diffs for merges?** A merge's file delta must be attributed to one parent
  to avoid double counting churn and co-change signals in the evolution engine.
- **Why author date rather than commit date?** Rebasing and cherry-picking change commit dates
  while preserving when the work was authored; for evolution studies author time is usually the
  meaningful signal, and commit time remains available for audit.
- **Trade-off:** first-parent extraction intentionally ignores changes introduced only along
  side-branch histories of a merge; full-history mode can be added later if needed.
