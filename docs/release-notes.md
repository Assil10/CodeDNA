# CodeDNA v0.1.0 — Release Notes (M10)

## Summary

CodeDNA v0.1.0 is the first complete release of the **Repository Intelligence and Architectural
Evolution Prediction Platform**. It reconstructs a repository's history and architecture, computes
explainable deterministic risk indicators, and — where enough leakage-free history exists —
reports an experimental, calibrated change-prediction result alongside a mandatory simple baseline.

The stable foundation is descriptive and deterministic analysis. Predictive ML is explicitly
experimental and reports `insufficient_data` with zero predictions whenever validation criteria
cannot be met. See [research-limitations.md](research-limitations.md) for the full validity
boundary.

## What ships

- **Backend:** FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL, Redis/Celery, structured
  JSON logging, checksummed filesystem artifact store, bearer auth, and secret redaction.
- **Analysis modules (A–H):** Git intelligence, static parsing (Python, JS/TS/TSX), typed
  architectural graph, evolution snapshots, deterministic explainable risk, experimental ML,
  grounded explanations, and JSON/PDF reports.
- **Frontend:** Seven hash-routed React/TypeScript pages backed by a typed API client, React Query,
  Cytoscape.js, and Recharts; no browser-side derivation of risk or predictions.
- **Operations:** Readiness-gated Docker Compose stack and GitHub Actions CI with a real-backend
  Chromium E2E integration job.

## Quick start

```bash
cp .env.example .env
docker compose -f infra/docker-compose.yml up --build
```

- UI: http://localhost:3000
- API health: http://localhost:8000/api/v1/health
- OpenAPI docs: http://localhost:8000/docs

For local development and full verification, see [development-guide.md](development-guide.md).

## Verification matrix

| Check | Command | Result |
| --- | --- | --- |
| Backend lint & format | `ruff check .`, `ruff format --check .` | clean (91 files formatted) |
| Backend typing | `mypy app` | clean (60 source files) |
| Backend tests | `pytest` | 122 passed |
| Frontend lint & types | `npm run lint`, `npm run typecheck` | clean |
| Frontend unit tests | `npm test` | 18 passed (3 files) |
| Production bundle | `npm run build` | built with no chunk-size warnings |
| Browser E2E (real backend) | `npm run test:e2e` | 4 passed (Chromium) |
| Compose topology | `docker compose -f infra/docker-compose.yml config --quiet` | valid |
| CI integration | `.github/workflows/ci.yml` → `integration` | E2E + Compose config |

`scripts/check.ps1` (Windows) and `scripts/check.sh` (Linux/macOS) run the full local matrix and
fail fast on any non-zero check.

## Integration findings resolved before release

- `is_merge` now requires multiple parents instead of any parent; regression assertions added in
  `backend/tests/test_git_intelligence.py` and `backend/tests/test_system_integration.py`.
- Credential-like tokens in untrusted commit messages are redacted at risk-evidence creation and
  again during JSON/PDF report serialization, in addition to database persistence.
- Windows read-only loose Git objects are handled during E2E harness cleanup.

## Known limitations

Summarized in [research-limitations.md](research-limitations.md): first-parent history, heuristic
rename detection, static-only language coverage, no runtime execution, deterministic scores that
are not failure probabilities, and experimental ML restricted to prior-only change-frequency
features with leakage-safe temporal validation.

## Versioning

CodeDNA uses semantic versioning for releases. This release is tagged `v0.1.0`; milestone commits
remain immutable on `main` with no history rewriting. See [CHANGELOG.md](../CHANGELOG.md) for the
complete M0–M10 milestone map.
