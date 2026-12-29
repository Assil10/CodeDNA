# System Design

## Runtime topology

```mermaid
flowchart TB
    Browser[Browser / UI :3000] -->|/api/*| Nginx[Nginx]
    Nginx --> Backend[FastAPI :8000]
    Browser -->|direct local dev| Backend
    Backend --> DB[(PostgreSQL 16)]
    Backend --> Redis[(Redis 7)]
    Backend --> Artifacts[(Artifact storage)]
    Worker[Celery worker] --> Redis
    Worker --> DB
    Worker --> Artifacts
    Worker --> Temp[Isolated clone workspace]
```

The Compose stack contains `db`, `redis`, `backend`, `worker`, and `frontend`. `backend` and
`worker` share the same image, artifact volume, and clone volume; `CODENA_ANALYSIS_MODE=celery`
queues runs on the worker while `sync` executes them inline for local development. `db` and `redis`
gate `backend` on `service_healthy`; `backend` exposes an HTTP healthcheck on `/api/v1/health` that
gates `worker` and `frontend`, and `frontend` has its own HTTP healthcheck.

## Configuration

All runtime settings are prefixed with `CODENA_` and validated by `app/core/config.py`. Copy
`.env.example` to `.env` for local development. Sensitive values (`secret_key`, database password)
are never returned by API endpoints; `/api/v1/health/config` exposes only non-sensitive capabilities
and resource limits.

Production requires `CODENA_SECRET_KEY` and fails fast at startup if absent.

## Untrusted repository handling (design contract)

- Cloning is restricted to configured `allowed_clone_hosts`; local imports must resolve inside a
  designated safe root and reject symlink escapes and path traversal.
- Clone size, commit count, file count, and timeout limits are enforced from configuration.
- Repositories are cloned into isolated temporary directories managed by the analysis service.
- Source files are read and parsed as text/ASTs. **No repository-provided scripts, hooks, or
  build commands are ever executed.**
- API responses must not leak absolute server paths or secret-like strings found in repository
  content.

Implemented and documented in [security.md](security.md).

## Background processing

Large repository analyses are executed asynchronously by Celery workers. API requests record an
`analysis_run` and return immediately; clients poll run status or subscribe to updates. This design
keeps HTTP requests non-blocking and lets analyses be reproduced against pinned commit SHAs.

## Observability

Structured JSON logs include `timestamp`, `level`, `logger`, `message`, and optional correlation
fields (`analysis_run_id`, `repository_id`, `commit_sha`, `task_id`) for tracing a run across API
and worker processes.
