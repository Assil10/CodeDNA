# Evolution Engine (Module D)

## Problem it solves

Static snapshots cannot show how a codebase got there. Risk and instability prediction require
historical evidence: how often files change, how much churn they accumulate, who touched them,
which files move together across commits, and what the repository looked like immediately before
any given commit. Naive path-based counting breaks on renames and leaks future information into
predictive features.

## How it works internally

```
CommitHistory (M1: newest-first commit details with first-parent file changes)
        │
        ▼  _chronological(): topology-aware oldest-first by (author_date, sha)
_EvolutionState.apply_commit()
   ├── alias_to_canonical rename chaining (old path → new path)
   ├── per-file accumulators: change_count, insertions, deletions, contributors, lifecycle
   └── pairwise co-change counters over distinct canonical paths per commit
        │
        ├── analyze()        → EvolutionAnalysis (files, co_changes, summary)
        └── iter_snapshots() → EvolutionSnapshot per commit, features strictly BEFORE commit
```

`iter_snapshots()` previews canonical paths for the upcoming commit without mutating state, yields
the cumulative file table, and only then applies the commit. That ordering guarantees that
`EvolutionSnapshot.files` contains *no information from the snapshot's own commit or any later
commit*, while `changed_in_commit` provides the future label for M6 dataset construction.

## Algorithms and decisions

1. **Chronological ordering.** Commits are ordered oldest-first with a topology-aware Kahn sort
   whose priority queue is keyed by `(author_date, sha)`. Author date reflects when work was written
   even after rebases/cherry-picks; respecting parent edges on equal timestamps (Git has one-second
   resolution) prevents a child from being ordered before its parent. Shallow histories append
   unresolved commits deterministically. When `CommitHistory.truncated` is true, an explicit
   warning is attached to the summary.
2. **Rename-aware identity.** When a `RENAMED` change links `old_path → new_path`, all aliases
   pointing to the old canonical identity are rebound to the new path, the accumulated file state
   is carried forward (never reset), and historical co-change pair keys are remapped and merged.
   This prevents artificial birth/death events and split temporal coupling at renames.
3. **Churn and lifecycle.** Each commit contributes at most one change count per canonical path;
   insertions and deletions are summed (binary files contribute zero line counts). `churn =
   insertions + deletions`, contributors are normalized lowercase emails, and `created_in_sha` /
   `deleted_in_sha` / `is_alive` record the file's observed lifecycle within the analyzed history.
4. **Co-change and temporal coupling.** For each commit, unique canonical paths are paired and
   counted. For a pair `(a, b)` with `co = co_change_count`:
   - `confidence = co / min(changes(a), changes(b))` (how reliably a change in the less-frequent
     file also changes the other),
   - `jaccard = co / (changes(a) + changes(b) - co)` (overall overlap of their change sets).
   Both are reported with the raw count and commit range so consumers can apply their own support
   threshold. `max_files_per_commit` (default 50) and `max_co_change_pairs` (default 10,000) bound
   combinatorial cost; truncation produces warnings rather than silent loss.
5. **Leakage-safe snapshots.** `EvolutionSnapshot.files` holds cumulative `FileSnapshotStats` from
   strictly earlier commits only; `changed_in_commit` lists paths changed in the upcoming commit
   (intended as the future label). This is the foundation for M6's time-based train/test splits.

## How to test it

```powershell
Push-Location backend
.\.venv\Scripts\python -m pytest -q tests/test_evolution_engine.py tests/test_evolution_integration.py
Pop-Location
```

Unit tests use deterministic synthetic commit histories to verify rename chaining, churn formulas,
co-change Jaccard/confidence, deletion lifecycle, limits/warnings, and strict snapshot isolation.
Integration tests run the engine on a real hermetic Git repository built by `tests/git_helpers.py`.

## What to understand before an interview

- **Why rename resolution matters?** Without alias chaining, a renamed module loses its history:
  churn resets, contributors split, and co-change relationships fragment across two names.
- **Why is snapshot-before-commit the only safe design?** If features include the target commit's
  own churn, a model predicting "will this file change?" trivially sees the answer. Storing the
  cumulative state *before* each commit makes leakage impossible by construction.
- **Why both Jaccard and confidence?** Jaccard penalizes asymmetric activity (one file changes far
  more often), while confidence captures the conditional rule "if the quieter file changes, the
  other changes too". Neither implies causation — both are historical association measures.
- **Why first-parent diffs?** M1 already attributes a merge's delta to its first parent, so
  co-change counts are not inflated by counting the same merged work twice.
- **Trade-off:** co-change is pairwise and quadratic in files-per-commit; the configurable cap keeps
  giant generated commits from exhausting memory, at the cost of an explicit warning.
