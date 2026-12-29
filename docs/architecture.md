# Architecture

## Vision and scope

CodeDNA is a **modular monolith**: one deployable backend process (plus Celery workers for
background jobs) organized into independently testable analysis modules. This avoids distributed
system overhead while keeping strict boundaries between data ingestion, parsing, graph construction,
evolution analysis, deterministic risk detection, and experimental ML.

## Module map

| Module | Responsibility | Milestone |
| --- | --- | --- |
| `app/core` | Configuration, structured logging, constants, shared security primitives | M0 |
| `app/api` | FastAPI routers and Pydantic request/response schemas | M0, M3, M5, M7 |
| `app/db` | SQLAlchemy models, session management, Alembic migrations | Implemented (M7) |
| `app/modules/git_intel` | Clone/import, commits, file changes, branches, contributors | Implemented (M1) |
| `app/modules/static_analysis` | Pluggable Python/JS/TS Tree-sitter & AST parsers | Implemented (M2) |
| `app/modules/graph` | Typed directed graph, aggregation, cycles, metrics | Implemented (M3) |
| `app/modules/evolution` | Churn, co-change, snapshots, temporal coupling | Implemented (M4) |
| `app/modules/risk` | Deterministic indicators, evidence, hotspot detection | Implemented (M5) |
| `app/modules/ml` | Dataset generation, leakage-safe backtesting, models, explanations | Implemented (M6) |
| `app/modules/explanation` | Grounded natural-language explanations from stored evidence | Implemented (M7) |
| `app/modules/reporting` | JSON and PDF reports | Implemented (M7) |
| `app/services` | Analysis orchestration, artifact storage, Celery tasks | Implemented (M7) |

## Data flow

```mermaid
flowchart LR
    R[Git Repository] --> G[Git Intelligence]
    G -->|commits, file changes| P[Static Analysis]
    P -->|ParsedFile IR| AG[Architectural Graph]
    AG --> EV[Evolution Engine]
    AG --> RK[Deterministic Risk Engine]
    EV --> RK
    EV --> ML[Predictive Instability Engine]
    RK --> EX[Explanation Engine]
    ML --> EX
    RK --> API[FastAPI + PostgreSQL + Artifact Store]
    ML --> API
    EX --> API
    API --> UI[React / Cytoscape / Recharts]
    API --> REP[JSON / PDF Reports]
```

## Key architectural decisions

### 1. Intermediate representation for parsers (M2)

Each language parser emits a common `ParsedFile` structure containing path, language, symbols
(classes/functions), imports, and complexity metrics. Graph construction and evolution analysis
depend only on this IR, so adding a language means adding a parser, not rewriting downstream
modules. Statically confirmed imports and inferred relationships are kept in separate fields.

### 2. Relationship-typed graph (M3)

Edges carry an explicit `EdgeKind` (`imports`, `contains`, `calls`, `depends_on`,
`co_changes_with`). Metrics are computed over a specified edge subset, never over an undifferentiated
edge soup. Package-level aggregation is a derived projection of file-level nodes with an explicit
mapping from files to packages.

### 3. Evidence-first risk versus probabilistic ML (M5/M6)

Deterministic risk findings and ML predictions are separate data entities and separate UI views.
Every deterministic finding stores its formula version, metrics, evidence commit range, and
confidence/evidence completeness. ML outputs store model version, horizon, probability, calibration
metadata, and feature attributions. Neither is presented as certainty.

### 4. Temporal discipline in ML (M6)

Features at time *t* are computed strictly from commits with timestamp `< t`; labels use a fixed
future window `[t + gap, t + gap + horizon)` with `gap >= 1`. Evaluation uses purged
expanding-window time-based splits (purge = gap + horizon), never random row splits. A constant
historical-frequency baseline is a mandatory comparator; models and thresholds are selected on
validation folds only, and insufficient history returns an explicit no-prediction result.

### 5. Artifact storage outside PostgreSQL (M7)

Normalized relational tables hold entities, metrics, findings, and experiment metadata. Large
serialized graphs, cached snapshots, trained model files, and PDFs are stored on the filesystem
under `CODENA_ARTIFACT_ROOT` and referenced by checksum/path metadata in the database.

### 6. Dependency injection for configuration and services

`create_app(settings)` accepts a validated `Settings` instance. Tests inject isolated settings and
avoid reading developer `.env` files or mutating global state.

### 7. Frontend state and rendering boundaries (M8)

The React frontend uses hash routing for seven read/action pages and React Query for server state,
with typed DTO parity against `app/api/schemas.py`. Bold numbers do not live in the browser:
Cytoscape renders checksummed graph artifacts, Recharts plots extracted commit history, and
`GroundedExplanationView` displays backend-generated explanations verbatim. A bearer token, when
required, is held only in memory. See [frontend.md](frontend.md).

### 8. System integration and readiness (M9/M10)

Playwright E2E specs drive a real FastAPI server, isolated SQLite/artifact/clone roots, a generated
multi-commit Git repository, and the built frontend served by `vite preview`. Compose services use
`service_healthy` gates rather than simple start-order dependencies. GitHub Actions executes the
same browser suite and validates the Compose configuration. See
[system-integration.md](system-integration.md) and [release-notes.md](release-notes.md).

## Implemented in M0

- `app/core/config.py`: `pydantic-settings` validated config with resource limits, allow-lists,
  broker/result URLs, and fail-fast production secret validation.
- `app/core/logging.py`: JSON formatter and `dictConfig` setup with contextual fields.
- `app/api/health.py`: liveness and non-sensitive capability summary endpoints.
- `app/main.py`: application factory with lifespan logging and CORS.
- `frontend/src`: typed API client and application shell displaying real backend status.
