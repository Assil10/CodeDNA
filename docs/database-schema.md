# Database Schema

PostgreSQL 16 holds normalized entities, measured metrics, findings, and experiment metadata.
The single declarative source of truth is `backend/app/db/models.py`; Alembic migration
`0001_initial` creates the schema from `Base.metadata` (and supports downgrade). SQLite is
used only for hermetic tests and local development; JSON columns use portable `JSON` with a
PostgreSQL `JSONB` variant.

## Tables

| Table | Grain | Key columns |
| --- | --- | --- |
| `repositories` | One per imported source | `id`, `name`, `source_kind`, `source_value`, `head_sha`, `is_shallow` |
| `analysis_runs` | One per analysis execution | `id`, `repository_id`, `commit_sha`, `status`, `started_at`, `finished_at`, `error_message`, `warnings`, `summary` |
| `commits` | One per analyzed commit per repository | `id`, `repository_id`, `sha` (unique with repository), `parents`, `author_*`, `committer_*`, `message`, `is_merge` |
| `file_changes` | One per first-parent file change | `id`, `commit_id`, `path`, `old_path`, `kind`, `insertions`, `deletions`, `is_binary` |
| `file_metrics` | One per file per run | `analysis_run_id`, `path`, churn/count/contributor metrics, static `complexity`/`function_count`/`sloc`, `fan_in`/`fan_out`, `aliases` |
| `co_changes` | One per co-changing pair per run | `analysis_run_id`, `source`, `target`, `co_change_count`, `jaccard`, `confidence`, `first_commit_sha`, `last_commit_sha` |
| `risk_findings` | One per deterministic finding per run | `finding_id`, `category`, `severity`, `target`, `score`, `formula_version`, `formula`, `assumptions`, `metrics`, `evidence`, `explanation`, `suggested_investigation`, `confidence`, `evidence_completeness`, `limitations` |
| `ml_experiments` | One per run | `status`, `insufficient_reason`, `ml_version`, `selected_model`, `decision_threshold`, `window`, `dataset`, `validation_metrics`, `held_out_metrics`, `baseline_held_out_metrics`, `candidate_results`, `folds`, `beats_baseline`, `warnings`, `limitations` |
| `ml_predictions` | One per file per experiment | `path`, `probability`, `model`, `explanation_method`, `baseline_log_odds`, `feature_attributions`, `limitations` |
| `artifacts` | One per artifact kind per run | `kind`, `relative_path`, `checksum_sha256`, `size_bytes`, `media_type` |

## Design rationale

- **Normalized history, compact derived views.** Commits and file changes are stored once per
  repository and reused across re-runs; churn, co-change, findings, and predictions are scoped
  to a specific `analysis_run_id` pinned to a commit SHA.
- **Separate deterministic and ML entities.** `risk_findings` and `ml_experiments` /
  `ml_predictions` never share a score column, preventing opaque ML output from being mixed
  into deterministic indicators.
- **Evidence and formulas are stored, not recomputed in prose.** `risk_findings` keeps the exact
  metrics, evidence items, formula, and limitations used to generate the explanation.
- **Large outputs live outside PostgreSQL.** Graphs, Cytoscape elements, JSON reports, and PDFs
  are stored under `CODENA_ARTIFACT_ROOT` with checksum/path metadata in `artifacts`; the API
  verifies checksums before returning bytes.
- **Cascades.** Deleting a repository or run cascades to all dependent rows, verified in
  `tests/test_db_models.py`.

## Migrations

```powershell
Push-Location backend
.\\.venv\\Scripts\\python -m alembic upgrade head
.\\.venv\\Scripts\\python -m alembic downgrade base
Pop-Location
```

`alembic/env.py` reads `CODENA_DATABASE_URL` through validated `Settings` rather than the
unvalidated URL in `alembic.ini`.
