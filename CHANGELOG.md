# Changelog

All notable changes to CodeDNA are documented here. Milestones are committed sequentially to
`main`; each commit corresponds to one deliverable in the M0–M10 plan.

## [0.1.0] — Final Release (M10)

### Added

- Consolidated [research limitations](docs/research-limitations.md) covering Git history, static
  parsing, graph reconstruction, deterministic risk, experimental ML, and deployment boundaries.
- Final [release notes and verification matrix](docs/release-notes.md) with reproducibility steps.

### Changed

- Clarified the architecture data-flow diagram: predictive backtesting consumes evolution snapshots
  only; static HEAD graph metrics are excluded from training to prevent temporal leakage.
- README milestone status marks M0–M10 implemented and links all module learning notes.

### Verified

- `scripts/check.ps1` / `scripts/check.sh`: Ruff lint + format, mypy, 122 backend pytest cases,
  ESLint, strict TypeScript, 18 Vitest cases, production build without chunk warnings, and
  4 Playwright E2E specs against a real FastAPI + Git backend.
- `docker compose -f infra/docker-compose.yml config --quiet`: valid readiness-gated topology.
- GitHub Actions `integration` job exercises Chromium E2E and Compose config validation.

## Milestones

| Milestone | Commit | Deliverable | Learning notes |
| --- | --- | --- | --- |
| M0 — Foundation | `63f0b31` | Typed config, structured JSON logging, health endpoints, frontend shell, Compose, CI | [development-guide.md](docs/development-guide.md) |
| M1 — Git Intelligence | `ca0000e` | Safe clone/import, lossless plumbing extraction, commits/renames/changes, incremental reanalysis | [git-analysis.md](docs/git-analysis.md) |
| M2 — Static Code Analysis | `cd2d91a` | Python AST + Tree-sitter JS/TS/TSX parsers, shared `ParsedFile` IR, McCabe complexity | [static-analysis.md](docs/static-analysis.md) |
| M3 — Architecture Graph | `e1b524a` | Relationship-typed file/package graphs, edge-scoped metrics, cycles, Cytoscape projection | [graph-engine.md](docs/graph-engine.md) |
| M4 — Evolution Engine | `547370b` | Topology-aware chronology, rename-aware churn, co-change coupling, leakage-safe snapshots | [evolution-analysis.md](docs/evolution-analysis.md) |
| M5 — Risk Engine | `aa0fd61` | Deterministic `v1.0.0` findings with formulas, metrics, evidence, confidence, investigation | [risk-model.md](docs/risk-model.md) |
| M6 — Predictive ML | `d169e4c` | Prior-only features, purged expanding-window folds, baseline, calibration, faithful attributions | [ml-methodology.md](docs/ml-methodology.md) |
| M7 — Backend Completion | `a849132` | Normalized SQLAlchemy + Alembic, checksummed artifacts, Celery, auth/redaction, JSON/PDF reports | [backend-completion.md](docs/backend-completion.md), [api-reference.md](docs/api-reference.md), [security.md](docs/security.md), [database-schema.md](docs/database-schema.md) |
| M8 — Frontend Implementation | `40ad770` | Seven evidence-backed pages, typed API client, React Query, hash routing, memory-only auth | [frontend.md](docs/frontend.md) |
| M9 — System Integration | `641ed9f` | Real-backend Playwright E2E, cross-module invariants, CI integration job, Compose healthchecks | [system-integration.md](docs/system-integration.md) |
| M10 — Final Release | `0.1.0` | Consolidated limitations, release verification, documentation audit | [research-limitations.md](docs/research-limitations.md), [release-notes.md](docs/release-notes.md) |

## Release principles

- No mocked responses or fabricated predictions anywhere in the shipped application or test suite.
- Every risk finding is grounded in stored metrics and evidence with an explicit formula and caveats.
- Predictive ML remains experimental with fixed windows, purged time-based validation, a mandatory
  historical-frequency baseline, and honest `insufficient_data` reporting.
- Analyzed repositories are untrusted input: host/path validation, resource limits, no code
  execution, secret redaction, and no absolute server paths in API responses.
