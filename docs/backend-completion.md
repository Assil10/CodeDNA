# Backend Completion — Modules G & H and Persistence (M7)

## Problems it solves

M0–M6 produced pure, testable analysis engines, but no durable, queryable product. M7 connects
them into a reproducible pipeline, persists normalized results in PostgreSQL, exposes them via
a typed REST API, executes long analyses in Celery workers, generates grounded explanations
from stored evidence only, and renders JSON/PDF reports.

## Internals

```text
POST /api/v1/analyses (validate source, pin commit_sha)
        │
        ├─ sync  ─► AnalysisService.start_analysis ─► _execute() ─► 201
        └─ celery ─► AnalysisRunRow(queued) ─► run_analysis_task.delay ─► 202
                                                       │
                                    worker: AnalysisService.run_analysis()
                                                       │
   GitIntelligenceService.extract_history() ──► EvolutionEngine.analyze()/iter_snapshots()
                                                       │
   StaticAnalysisService.analyze_repository(HEAD) ──► GraphService.build()
                                                       │
                       RiskEngine.assess()  ◄──────────┴──► PredictiveMLService.run()
                                       │                        │
                            ExplanationEngine ◄─────────────────┘
                                       │
                       ReportService (JSON + ReportLab PDF)
                                       │
        ┌──────────────────────────────┼──────────────────────────────┐
        ▼                              ▼                              ▼
  PostgreSQL (normalized rows)   ArtifactStore (checksummed)     API read models
```

### Module G — Explanation Engine

`ExplanationEngine` renders prose exclusively from persisted `RiskFinding` and `MLExperiment`
objects. For findings it cites the formula, evidence items, metrics, assumptions, and
evidence-completeness heuristic. For predictions it uses exact/log-odds or ablation feature
attributions and held-out calibration metrics. It never invents causal claims, and explicitly
states that findings are heuristics and ML outputs are experimental estimates.

### Module H — Reporting

`ReportService` builds `CodeDNAReport` (versioned, timestamped, with warnings) and renders
deterministic JSON and a multi-section PDF via ReportLab. PDF text is XML-escaped and tables
repeat headers across pages. Reports are stored as checksummed artifacts, not generated on the
fly from mutable state.

### Persistence and orchestration

- `app/db/models.py` defines 10 normalized tables with `JSONB` on PostgreSQL, `JSON` on SQLite;
  `alembic/versions/0001_initial_schema.py` creates/drops the schema from `Base.metadata`.
- `AnalysisService` opens a repository once, pins `commit_sha` at submission, reuses existing
  `CommitRow`s across re-runs, and records successes/failures with redacted error strings.
- Six artifacts per run: typed file/package graphs, Cytoscape projections, JSON report, PDF report.
- `create_app(settings)` injects settings and `DatabaseSession` on `app.state`, avoiding global
  mutable state; SQLite schemas are created at lifespan startup while PostgreSQL uses Alembic.

### API and security boundary

Response models (`app/api/schemas.py`) intentionally omit `source_value` (local absolute paths)
and pass untrusted text through `redact_secrets()` before storage and serialization.
`require_auth` enforces constant-time bearer-token comparison only when `auth_enabled`.
See [security.md](security.md) and [api-reference.md](api-reference.md).

## Why these decisions

1. **Normalized rows + filesystem artifacts.** PostgreSQL is for querying, joining, and filtering
   findings/metrics; large nested graphs and PDFs would bloat rows and indexes. Checksums in the
   `artifacts` table make the filesystem boundary auditable and tamper-evident.
2. **Pin the commit SHA at submission.** A remote branch can move between API submission and
   worker execution. Recording `head_sha` and extracting history with `stop_at` keeps the run
   reproducible against the commit the user requested.
3. **Grounded explanations instead of free-form LLM prose.** Rendering prose from stored formulas,
   metrics, and evidence guarantees that every sentence is reproducible, testable, and impossible
   to disconnect from the data behind it.
4. **Sync and Celery modes behind one service.** Local development and tests stay dependency-free
   (`CODENA_ANALYSIS_MODE=sync`), while Compose defaults to queued execution with a dedicated
   worker — without duplicating pipeline logic.
5. **Persist failures too.** A failed run has an explicit status and redacted error message so the
   UI can surface it rather than leaving an orphaned `running` row.

## Testing

```powershell
Push-Location backend
.\\.venv\\Scripts\\python -m pytest -q tests/test_artifact_store.py tests/test_db_models.py `
  tests/test_explanation_reporting.py tests/test_analysis_service.py tests/test_api.py
Pop-Location
```

Coverage includes artifact confinement/checksums, schema cascades, secret redaction, grounded
explanation content, JSON/PDF rendering for evaluated and insufficient-data experiments,
full pipeline persistence on a real Git repository, idempotent re-runs, queued dispatch and
worker execution, persisted failure handling, full API workflow, validation errors, and auth.

## What to understand before an interview

- **Why pinned commit SHAs?** Distributed queues introduce a time gap between request and
  execution; pinning the SHA gives reproducible analysis even when `main` advances.
- **Why checksum artifacts?** Files outside the database can be corrupted or replaced; storing
  SHA-256 alongside path metadata lets the API detect tampering before serving bytes.
- **Why `JSONB` plus normalized columns?** frequently filtered fields (status, severity, score,
  date) belong in indexed columns, while variable evidence/formula payloads belong in JSON.
  Putting everything in one JSON blob kills queryability; normalizing everything into an
  entity-attribute-value table kills performance.
- **Why redact at the boundary?** Untrusted repository text (commit messages, paths, evidence) can
  contain credentials. Redacting before storage and before responses prevents accidental leakage
  through logs, exports, and reports.
- **Why sync/Celery abstraction?** It lets the same orchestration be tested hermetically without
  Redis while still scaling long analyses in production.
- **Why eager/selectin loading?** Returning SQLAlchemy ORM rows after closing a session causes
  `DetachedInstanceError` on lazy relationships (`predictions`, `changes`). Explicit eager loading
  makes request behavior predictable and avoids N+1 queries.
