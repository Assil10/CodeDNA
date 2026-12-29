# CodeDNA

**Repository Intelligence and Architectural Evolution Prediction Platform**

CodeDNA turns a Git repository into a versioned, measurable, and explorable model of its
architecture — both *as it is now* and *how it got here*.

## What makes CodeDNA different from conventional static analysis tools

Most static analyzers describe a single snapshot: current imports, current complexity, current
cycles. CodeDNA adds three capabilities that snapshot-only tools cannot provide:

1. **Historical reconstruction.** Commits, file changes, renames, deletions, snapshots, code churn,
   and co-change patterns are first-class data, not an afterthought. Components that are structurally
   separate but repeatedly modified together become visible.
2. **Explainable, evidence-backed risk indicators.** Every finding records its formula, supporting
   metrics, historical evidence, confidence/evidence completeness, and a concrete investigation
   suggestion. Deterministic indicators are stored separately from ML outputs — no opaque scores.
3. **Honest, temporally validated prediction research.** A module-level instability prediction task
   with fixed lookback/label windows, purged time-based splits, simple historical-frequency
   baselines, calibration, and per-period evaluation. If a repository has too little history, the
   system reports that no validated model is available rather than fabricating predictions.

This is an open-source engineering and research project. The predictive engine is explicitly
**experimental**; descriptive and deterministic analyses are the stable foundation.

## Current status

| Milestone | Status |
| --- | --- |
| M0 — Foundation | Implemented |
| M1 — Git Intelligence | Implemented |
| M2 — Static Code Analysis | Implemented |
| M3 — Architecture Graph | Implemented |
| M4 — Evolution Engine | Implemented |
| M5 — Risk Engine | Implemented |
| M6 — Predictive ML | Implemented |
| M7 — Backend Completion | Implemented |
| M8 — Frontend Implementation | Implemented |
| M9 — System Integration | Implemented |
| M10 — Final Release | Implemented (`v0.1.0`) |

M0 delivers the repository foundation (typed configuration, structured logging, health endpoints,
frontend shell, Docker Compose, CI). M1 adds safe repository cloning/import, commit and file-change
extraction, branch/contributor inspection, historical tree access, and incremental reanalysis. M2
adds pluggable Python/JS/TS static parsing into a shared IR with imports, symbols, complexity metrics,
and historical snapshot analysis. M3 builds relationship-typed file and package graphs with
edge-scoped metrics, cycle detection, and Cytoscape/JSON serialization. M4 reconstructs rename-aware
churn, co-change coupling, and leakage-safe historical snapshots. M5 produces deterministic,
evidence-backed risk findings with explicit formulas, metrics, and investigation guidance.
Module documentation: [Git analysis](docs/git-analysis.md), [Static analysis](docs/static-analysis.md),
[Architecture graph](docs/graph-engine.md), [Evolution engine](docs/evolution-analysis.md),
[Risk model](docs/risk-model.md), [ML methodology](docs/ml-methodology.md),
[Backend completion](docs/backend-completion.md), [Frontend implementation](docs/frontend.md),
[System integration](docs/system-integration.md).

## Technology stack

- **Backend:** Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL
- **Analysis:** GitPython, Tree-sitter, Python AST, NetworkX, Radon, Pandas, NumPy
- **ML:** Scikit-learn, XGBoost, SHAP (PyTorch only if justified by measured results)
- **Frontend:** React, TypeScript, Vite, Tailwind CSS, Cytoscape.js, Recharts
- **Infrastructure:** Docker, Docker Compose, Redis, Celery, GitHub Actions, Pytest, Playwright

## Quick start (Docker Compose)

```bash
cp .env.example .env
docker compose -f infra/docker-compose.yml up --build
```

- Frontend: http://localhost:3000
- Backend API: http://localhost:8000/api/v1/health
- OpenAPI docs: http://localhost:8000/docs

## Local development

Windows (PowerShell):

```powershell
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -e "backend[dev]"
Push-Location backend; .\.venv\Scripts\python -m pytest; Pop-Location
cd frontend; npm install; npm test; npm run build; npx playwright install chromium; npm run test:e2e
```

Or run all checks from the repository root with `./scripts/check.ps1` (Windows) or
`./scripts/check.sh` (Linux/macOS).

See [docs/development-guide.md](docs/development-guide.md) for details and
[.env.example](.env.example) for all configuration variables.

## Documentation

- [Architecture](docs/architecture.md) · [System design](docs/system-design.md)
- [Development guide](docs/development-guide.md)
- [Release notes](docs/release-notes.md) · [Changelog](CHANGELOG.md) ·
  [Research limitations](docs/research-limitations.md)
- Architecture diagram: [docs/diagrams/architecture.mmd](docs/diagrams/architecture.mmd)

Further module documents (`git-analysis.md`, `static-analysis.md`, `graph-engine.md`,
`evolution-analysis.md`, `risk-model.md`, `ml-methodology.md`, `backend-completion.md`,
`frontend.md`, `system-integration.md`, `api-reference.md`, `security.md`, `database-schema.md`,
`research-limitations.md`) are written
alongside their respective milestones.

## Security principles

Analyzed repositories are treated as **untrusted input**: clone hosts and resource limits are
configured centrally, paths are validated before use, and source code is parsed as text — never
executed. See `CODENA_ALLOWED_CLONE_HOSTS` and `CODENA_MAX_*` in [.env.example](.env.example).

## License

MIT — see [LICENSE](LICENSE).
