<div align="center">

# CodeDNA

### Repository Intelligence & Architectural Evolution Prediction Platform

Turn Git history into a measurable, explainable model of software architecture — what the system looks like now, how it evolved, where deterministic risk is accumulating, and whether change-prone files can be predicted **honestly** from leakage-free historical evidence.

[![CI](https://github.com/Assil10/CodeDNA/actions/workflows/ci.yml/badge.svg)](https://github.com/Assil10/CodeDNA/actions/workflows/ci.yml)
![Release](https://img.shields.io/badge/release-v0.1.0-2563eb)
![Python](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)
![TypeScript](https://img.shields.io/badge/typescript-5.x-3178C6?logo=typescript&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-16a34a)

[Quick Start](#quick-start) · [Screenshots](#product-tour) · [Architecture](#architecture) · [Documentation](#documentation) · [Research Limits](docs/research-limitations.md)

</div>

---

## Why CodeDNA

Most static analyzers describe a single snapshot: current imports, current complexity, current cycles. Useful — but incomplete. Real engineering risk is shaped by **time**: files that churn together, modules that absorb responsibility, ownership gaps, and structural hotspots that keep changing.

CodeDNA adds three capabilities that snapshot-only tools cannot provide:

| Capability | What it does | Why it matters |
| --- | --- | --- |
| **Historical reconstruction** | Rebuilds commits, file changes, renames, churn, snapshots, and temporal co-change from real Git history. | Reveals components that are structurally separate but repeatedly modified together. |
| **Explainable deterministic risk** | Produces versioned findings with formulas, metrics, historical evidence, assumptions, confidence, and investigation steps. | Every score is auditable. No opaque “risk = 73”. |
| **Honest predictive research** | Runs a leakage-safe change-prediction experiment with fixed windows, purged time splits, a historical-frequency baseline, PR-AUC/calibration, and per-prediction attributions. | If history is insufficient or the model does not beat baseline, CodeDNA reports that explicitly — it never fabricates predictions. |

> **Project stance:** descriptive and deterministic analyses are the stable foundation. Predictive ML is **experimental** and is presented separately from deterministic risk.

---

## Product Tour

The UI is evidence-first: every chart, graph, finding, and report is rendered from real API payloads and stored artifacts. No hardcoded demo data.

### Overview — run control and evidence window
Start an analysis from a local repository path or an allow-listed Git URL, inspect run status, evidence window, warnings, and repository/run history.

![Overview page](docs/screenshots/overview.png)

### Explorer — rename-aware file metrics and commit detail
Sort and filter file metrics, inspect canonical paths and aliases, review co-change coupling, and expand first-parent commit diffs.

![Explorer page](docs/screenshots/explorer.png)

### Graph — typed architecture, not an edge soup
Explore file/package dependency graphs with explicit edge semantics (`imports`, `contains`, `depends_on`), coupling, instability, PageRank, and cycle visibility.

![Graph page](docs/screenshots/graph.png)

### Timeline — how the repository evolved
Inspect insertions/deletions, cumulative churn, contributor activity, and chronological commit history reconstructed from Git.

![Timeline page](docs/screenshots/timeline.png)

### Risk — deterministic findings with evidence
Review versioned findings with formula, score inputs, evidence commits, confidence, limitations, and suggested investigations.

![Risk page](docs/screenshots/risk.png)

### Predictions — calibrated experiment or honest insufficiency
See dataset/fold details, validation-vs-baseline metrics, calibration, and feature attributions. When data is insufficient, the UI shows why instead of inventing results.

![Predictions page](docs/screenshots/predictions.png)

### Reports — checksummed JSON/PDF artifacts
Download auditable report artifacts produced by the backend and inspect grounded report summaries.

![Reports page](docs/screenshots/reports.png)

---

## Core Capabilities

### A. Git intelligence
- Safe repository import (allow-listed remote hosts or confined local roots).
- Lossless commit extraction with first-parent semantics, rename/copy detection metadata, numstat, and binary handling.
- Branch/contributor inspection and historical tree access.
- Incremental reanalysis support by pinned commit SHA.

### B. Static code analysis
- Pluggable parsers with a shared `ParsedFile` intermediate representation.
- Python (`ast`) and JavaScript/TypeScript/TSX (Tree-sitter).
- Functions/classes/imports, explicit McCabe cyclomatic complexity, LOC, and confirmed-vs-inferred relationship confidence.

### C. Architectural graph engine
- Relationship-typed directed graph (`imports`, `contains`, `calls`, `depends_on`, `co_changes_with`).
- File-level graph + derived package-level projection with auditable mapping.
- Edge-scoped PageRank, fan-in/fan-out, instability, cycle detection (SCC + Johnson), and Cytoscape/JSON serialization.

### D. Evolution & temporal coupling
- Topology-aware chronological ordering keyed by `(author_date, sha)`.
- Rename-aware canonical path aliases and cumulative churn metrics.
- Temporal co-change coupling with raw counts and Jaccard signal.
- Leakage-safe `EvolutionSnapshot`s (state before each commit) for ML backtesting.

### E. Explainable risk engine
- Deterministic `FORMULA_VERSION = 1.0.0` findings.
- Categories cover churn hotspots, god files, dependency hubs, instability, knowledge concentration, risky cycles, and temporal coupling.
- Each finding includes: score, formula, metrics, evidence commits, explanation, assumptions, limitations, confidence, evidence completeness, and suggested investigation.

### F. Predictive ML (experimental)
- **Task:** estimate which canonical file paths are likely to change in a fixed future window.
- **Features:** 9 prior-only evolution features computed strictly before boundary `t`.
- **Validation:** purged expanding-window time splits (`purge = gap + horizon`), validation-only model/threshold selection.
- **Baseline:** mandatory `HistoricalFrequency` comparator.
- **Metrics:** PR-AUC, ROC-AUC, precision, recall, F1, Brier score, ECE, calibration bins.
- **Explainability:** exact standardized log-odds attributions for logistic regression; approximate single-feature ablation for histogram gradient boosting.
- **Honesty rule:** insufficient history / class coverage / valid folds => `insufficient_data` with zero predictions.

### G/H. Explanations, API, reports, and platform
- Grounded explanation engine renders prose from stored metrics/evidence only.
- FastAPI endpoints for analyses, runs, commits, graph, findings, predictions, reports, and health/config.
- Normalized PostgreSQL schema + Alembic migrations; checksummed filesystem artifacts for graphs/reports.
- JSON and PDF report generation.
- Celery worker mode for queued analyses; sync mode for deterministic local/dev runs.

---

## Architecture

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

**Design principles**
- **Modular monolith.** One deployable backend with strict module boundaries and independently testable services.
- **Evidence before claims.** Findings and explanations are grounded in stored metrics and historical evidence.
- **Deterministic ≠ predictive.** Risk indicators and ML outputs are separate entities, APIs, and UI views.
- **Leakage-safe ML.** No future commit information crosses the feature boundary; no random row splits.
- **Untrusted input by default.** Repositories are parsed as data, never executed.

More detail: [docs/architecture.md](docs/architecture.md) · [docs/system-design.md](docs/system-design.md) · [docs/diagrams/architecture.mmd](docs/diagrams/architecture.mmd)

---

## Technology Stack

| Layer | Technologies |
| --- | --- |
| Backend | Python 3.12+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL |
| Analysis | GitPython, Tree-sitter, Python AST, NetworkX, Radon, Pandas, NumPy |
| ML | Scikit-learn, XGBoost, SHAP (PyTorch only when justified by measured results) |
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Cytoscape.js, Recharts, TanStack Query |
| Infrastructure | Docker / Docker Compose, Redis, Celery, Nginx, GitHub Actions |
| Quality | Pytest, Vitest, Testing Library, Playwright (real-backend E2E), Ruff, mypy, ESLint |

---

## Quick Start

### Run with Docker Compose

```bash
cp .env.example .env
docker compose -f infra/docker-compose.yml up --build
```

| Service | URL |
| --- | --- |
| Frontend UI | http://localhost:3000 |
| Backend health | http://localhost:8000/api/v1/health |
| OpenAPI docs | http://localhost:8000/docs |

The Compose stack starts PostgreSQL, Redis, backend, Celery worker, and frontend with readiness healthchecks (`service_healthy`) so dependent services wait for a real API response.

### Analyze a repository

1. Open the UI at `http://localhost:3000`.
2. Choose **local** or **remote** source.
3. For local analysis, provide a repository path inside the configured `CODENA_CLONE_ROOT` (or use the local dev workflow below).
4. For remote analysis, provide an `https://` or `git@host:path` URL from an allow-listed host.
5. Submit the run, then explore Graph, Timeline, Risk, Predictions, and Reports.

---

## Local Development

### Prerequisites
- Python 3.12+
- Node.js 22+
- Git 2.37+
- Docker Desktop / Docker Engine 24+ (optional, for full stack)

### Setup

```powershell
# Windows PowerShell
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -e "backend[dev]"
cd frontend
npm install
npx playwright install chromium
```

```bash
# Linux / macOS
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -e "backend[dev]"
cd frontend
npm install
npx playwright install chromium
```

### Run all checks

```powershell
./scripts/check.ps1
```

```bash
./scripts/check.sh
```

The full check runs: Ruff lint/format, mypy, backend pytest, frontend lint/typecheck, Vitest, production build, and real-backend Playwright E2E.

### Run services manually

```powershell
# Backend
Push-Location backend
$env:CODENA_DATABASE_URL = "sqlite:///./codena.db"
$env:CODENA_ANALYSIS_MODE = "sync"
.\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
Pop-Location

# Frontend (separate terminal)
cd frontend
npm run dev
```

---

## API Surface

Base prefix: `/api/v1`

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness and version |
| `GET` | `/config` | Non-sensitive runtime capabilities |
| `POST` | `/repositories/import` | Validate/import a repository source |
| `GET` | `/repositories` / `/repositories/{id}` | Repository records |
| `POST` | `/analyses` | Start or queue an analysis run |
| `GET` | `/runs` / `/runs/{id}` | Run status and full detail payload |
| `GET` | `/runs/{id}/commits` | Paginated commit history |
| `GET` | `/runs/{id}/graph?level=file|package&format=typed|cytoscape` | Graph artifact |
| `GET` | `/runs/{id}/findings` | Deterministic risk findings |
| `GET` | `/runs/{id}/predictions` | ML experiment/predictions |
| `GET` | `/runs/{id}/report?format=json|pdf` | Download report artifact |

Details: [docs/api-reference.md](docs/api-reference.md)

---

## Security & Trust Model

Analyzed repositories are treated as **untrusted input**.

- **No code execution.** Source files are parsed as text/AST; repository scripts/hooks are never run.
- **Clone/path validation.** Remote hosts are allow-listed; local imports are confined to configured roots; traversal/symlink escapes are rejected.
- **Resource limits.** Clone timeout/size, commit count, and snapshot file count are centrally configured.
- **Secret redaction.** Credential-like strings are redacted from persisted/API-visible outputs and report renderers.
- **Path confinement.** Artifact reads/writes are resolved inside `CODENA_ARTIFACT_ROOT`; API responses do not expose absolute server paths.
- **Auth boundary.** When `CODENA_AUTH_ENABLED=true`, analysis endpoints require `Authorization: Bearer <token>`; health/config remain public for probes.

See [docs/security.md](docs/security.md) and [.env.example](.env.example).

---

## Quality & Verification

The release is backed by automated checks, not screenshots alone:

| Area | Coverage |
| --- | --- |
| Backend unit/integration tests | 122 pytest cases (Git parsing, static analysis, graph metrics, evolution, risk, ML leakage/metrics, API, artifacts, DB, redaction) |
| Frontend unit tests | 18 Vitest + Testing Library cases (API client + all 7 pages/states) |
| End-to-end browser tests | 4 Playwright Chromium specs against a real FastAPI backend and generated Git repository |
| Static quality | Ruff, mypy (strict settings), ESLint, strict TypeScript |
| Delivery | Production Vite build, Docker Compose config validation, CI workflow with backend/frontend/integration jobs |

Release evidence: [docs/release-notes.md](docs/release-notes.md) · [CHANGELOG.md](CHANGELOG.md)

---

## Research Limitations (Read Before Interpreting Predictions)

CodeDNA is intentionally explicit about what it does **not** prove:

- Risk scores are **deterministic heuristics**, not probabilities of defects or outages.
- ML predicts **future file change likelihood** in a fixed window, not bugs or security incidents.
- Results depend on available Git history; shallow/truncated histories reduce confidence.
- Static analysis is limited to supported languages and cannot observe dynamic/runtime behavior.
- Rename detection, co-change coupling, and graph extraction are evidence-based approximations, not ground truth.
- A model that does not beat the historical-frequency baseline is not presented as a validated win.

Full details: [docs/research-limitations.md](docs/research-limitations.md) · [docs/ml-methodology.md](docs/ml-methodology.md)

---

## Documentation

| Document | Description |
| --- | --- |
| [architecture.md](docs/architecture.md) | Module boundaries, data flow, and architectural decisions |
| [system-design.md](docs/system-design.md) | Runtime topology, config, readiness, observability |
| [development-guide.md](docs/development-guide.md) | Local setup, checks, workflow |
| [api-reference.md](docs/api-reference.md) | Endpoint reference and payloads |
| [database-schema.md](docs/database-schema.md) | Normalized persistence model |
| [security.md](docs/security.md) | Threat model and controls |
| [git-analysis.md](docs/git-analysis.md) | Module A — Git intelligence |
| [static-analysis.md](docs/static-analysis.md) | Module B — static parsing and IR |
| [graph-engine.md](docs/graph-engine.md) | Module C — typed graph and metrics |
| [evolution-analysis.md](docs/evolution-analysis.md) | Module D — churn/co-change/snapshots |
| [risk-model.md](docs/risk-model.md) | Module E — deterministic risk findings |
| [ml-methodology.md](docs/ml-methodology.md) | Module F — leakage-safe prediction methodology |
| [backend-completion.md](docs/backend-completion.md) | Module G/H + platform completion |
| [frontend.md](docs/frontend.md) | Frontend data/state/rendering design |
| [system-integration.md](docs/system-integration.md) | Real E2E harness and integration invariants |
| [research-limitations.md](docs/research-limitations.md) | Validity boundaries and honest-failure behavior |
| [release-notes.md](docs/release-notes.md) | v0.1.0 release verification matrix |

---

## Repository Layout

```text
CodeDNA/
├── backend/                 # FastAPI app, analysis modules, tests, Alembic
│   ├── app/
│   │   ├── api/             # HTTP routes and schemas
│   │   ├── core/            # config, logging, redaction
│   │   ├── db/              # SQLAlchemy models/session
│   │   ├── modules/         # git_intel, static_analysis, graph, evolution, risk, ml, explanation, reporting
│   │   ├── services/        # orchestration + artifact store
│   │   └── worker/          # Celery app/tasks
│   └── tests/               # pytest suite
├── frontend/                # React + TypeScript UI
│   ├── src/                 # pages, components, typed API client, hooks
│   └── tests/e2e/           # Playwright real-backend specs
├── docs/                    # architecture, module notes, API/security/release docs
├── infra/                   # Docker Compose
├── scripts/                 # check scripts + E2E backend harness
├── CHANGELOG.md
└── README.md
```

---

## Release Status

**v0.1.0 — M0 to M10 complete.**

| Milestone | Scope | Status |
| --- | --- | --- |
| M0 | Foundation | ✅ |
| M1 | Git Intelligence | ✅ |
| M2 | Static Code Analysis | ✅ |
| M3 | Architecture Graph | ✅ |
| M4 | Evolution Engine | ✅ |
| M5 | Explainable Risk Engine | ✅ |
| M6 | Predictive ML (experimental) | ✅ |
| M7 | Backend Completion | ✅ |
| M8 | Frontend Implementation | ✅ |
| M9 | System Integration | ✅ |
| M10 | Final Release | ✅ |

---

## License

MIT — see [LICENSE](LICENSE).
