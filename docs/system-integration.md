# System Integration (M9)

## Problems it solves

M0–M8 built and unit-tested each layer in isolation, but nothing yet proved that a browser, a real
FastAPI server, a real Git history, PostgreSQL-compatible persistence, artifact checksums, and the
CI/Compose topology work together. M9 closes that gap with **real end-to-end tests and deployment
wiring**, with zero mocked API responses or fabricated analysis results:

- Browser actions drive genuine analysis runs from submission through all seven pages.
- Cross-module invariants (risk grounding, ML window/purge discipline, artifact integrity, secret
  redaction, path confinement) are asserted on complete persisted runs.
- CI executes the full browser suite and validates the Compose graph; Compose services declare
  readiness healthchecks and ordered dependencies.

## Internals

```text
Playwright (chromium, 1 worker)
  ├── webServer[0]: backend/.venv python scripts/e2e_backend.py  → 127.0.0.1:8000
  │     ├── temp SQLite + artifact/clone roots (tempfile.gettempdir()/codena-e2e-stack)
  │     ├── real Git history: build_history_repository(commits=28, files=7)
  │     └── create_app(Settings(analysis_mode="sync", allowed_clone_hosts=("github.com",)))
  └── webServer[1]: vite preview --host 127.0.0.1 --port 4173 --strictPort
        └── /api proxy → 127.0.0.1:8000 (configured in frontend/vite.config.ts)
                 │
                 ▼
  frontend/tests/e2e/codena.spec.ts  (4 specs, no route/API mocking)
```

### Real backend harness (`scripts/e2e_backend.py`)

The server harness is a Python entrypoint, not a fixture stub. It builds a deterministic local Git
repository (28 commits with real renames, merges, authors, and dates) inside the configured
`clone_root`, provisions an isolated SQLite database and artifact directory, and serves
`create_app(settings)` with `analysis_mode="sync"`. `allowed_clone_hosts` is restricted to
`github.com`, and CORS allows the preview origin only. On Windows, read-only loose Git objects are
cleared with an `onexc` handler before cleaning the temporary root.

Vite's `preview` block proxies `/api` to `127.0.0.1:8000`, so the E2E suite exercises the same
production bundle and HTTP contract that Nginx serves in Docker Compose. `playwright.config.ts`
resolves absolute tool paths (Windows-safe), reuses no existing servers, and retains traces and
screenshots only on failure.

### Browser coverage (`frontend/tests/e2e/codena.spec.ts`)

1. **Submission, evidence, and security:** health/config status, active run status and commit count,
   rejection of a non-allow-listed remote URL surfaced in an `alert`, valid local submission through
   the browser form, pinned-commit rerun increasing the Recent runs table, and no absolute server
   root in rendered text.
2. **Explorer, timeline, graph:** rename-aware file metrics and co-change coupling, expandable
   first-parent commit changes, chronological churn charts and contributor details, Cytoscape graph
   rendering with typed edge semantics and file/package toggle.
3. **Risk, ML, reports:** deterministic `v1.0.0` findings with historical evidence and suggested
   investigations, honest `insufficient_data` or validated calibration view, checksummed report
   artifacts, and an actual PDF download matching `codena-report-*.pdf`.
4. **Navigation resilience:** deep-link hash route (`/#/risk`) survives a full reload and preserves
   both active route and evidence-backed findings.

### Cross-module integration test (`backend/tests/test_system_integration.py`)

A single full pipeline run asserts invariants that no isolated unit test can see:

- Every deterministic finding has a formula version, formula, metrics, evidence, explanation,
  suggested investigation, bounded score/confidence/completeness, and a `grounded_in` reference back
  to its finding id.
- ML folds respect `purge_commits == gap_commits + horizon_commits`, with positive train and test
  sizes; `insufficient_data` yields zero predictions, while evaluated runs include held-out and
  baseline metrics plus attribution-backed predictions.
- Every stored artifact resolves inside `artifact_root` and its SHA-256 and byte size match the
  database record.
- Secrets injected into a commit message are redacted in commits, findings, and JSON/PDF reports;
  absolute `clone_root` and `artifact_root` paths never appear in API responses.
- `is_merge` is true only for multi-parent commits.

### CI and Compose topology

`.github/workflows/ci.yml` adds an `integration` job that installs backend dependencies into
`backend/.venv`, runs `npm ci`, installs Chromium with `npx playwright install --with-deps chromium`,
builds the frontend, runs `npm run test:e2e`, and checks
`docker compose -f infra/docker-compose.yml config --quiet`.

`infra/docker-compose.yml` now declares healthchecks for `backend` (HTTP `/api/v1/health` via
Python `urllib`) and `frontend` (HTTP `/` via BusyBox `wget`), plus `depends_on:
condition: service_healthy` for `worker` and `frontend`, so dependent services start only after
the API is genuinely serving requests rather than merely after container creation.

## Why these decisions

1. **Real server over mocks.** Mocking `/api/v1` would verify React rendering but miss serialization
   drift, auth/allow-list behavior, SQLite persistence, artifact checksums, and report generation.
   The E2E harness exercises the complete path from `git commit` to browser DOM.
2. **`vite preview` over `vite dev`.** Testing the built bundle confirms production chunking,
   `manualChunks`, hash routing, and the same `/api` proxy contract used behind Nginx.
3. **Sync mode for E2E, Celery for Compose.** Sync mode keeps browser tests deterministic without
   Redis/Celery timing races while still running every engine in-process; Compose validates the
   async worker wiring independently via healthchecks and config validation.
4. **Defense-in-depth redaction.** `redact_secrets` is applied where untrusted commit messages enter
   risk evidence (`risk/engine.py`) and again at report serialization (`reporting/service.py`), in
   addition to database persistence and API error handling. A single choke point is fragile when
   multiple serialized views (API DTOs, JSON artifacts, PDF text) exist.
5. **One worker, no retries locally.** The E2E suite shares one real backend and database; parallel
   workers would interleave runs and make assertions about active run and table counts flaky.

## Defects found and fixed during integration

- **`is_merge` misclassified linear commits.** `git_repository.py` previously set
  `is_merge=bool(parents_raw.split())`, flagging any non-root commit as a merge. It now uses
  `len(parents) > 1`, with a regression assertion in `test_git_intelligence.py` and the integration
  test.
- **Unredacted commit secrets in risk evidence and reports.** A test commit message containing a
  credential-like token propagated from `RiskEngine._commit_evidence` into the persisted JSON
  report artifact. Redaction now happens at evidence creation and at JSON/PDF report rendering.
- **Windows read-only Git objects blocked harness cleanup.** Loose objects created by `git` are
  read-only on Windows; the harness clears the flag before retrying deletion.

## Testing

```powershell
Push-Location frontend
npx playwright install chromium   # once per machine
npm run test:e2e
Pop-Location

Push-Location backend
.venv\Scripts\python -m pytest
Pop-Location

docker compose -f infra/docker-compose.yml config --quiet
```

`./scripts/check.ps1` and `./scripts/check.sh` now include `npm run test:e2e` after the unit and
build checks. CI runs the same suite on Ubuntu with `--with-deps chromium`.

## What to understand before an interview

- **What does an E2E test actually prove?** It proves system-level contracts (routing, proxying,
  serialization, persistence, submission flow, downloads), not algorithm correctness. Unit and
  property-style tests still own formula fidelity and leakage discipline.
- **Why make the harness build real Git history instead of checking in a fixture?** Generated
  history is deterministic, inspectable, and avoids committing binary `.git` blobs while still
  producing genuine renames, merges, and author dates for every engine.
- **Why healthcheck dependencies matter.** `depends_on` alone only waits for process start, not
  readiness. A backend that is still running Alembic migrations would cause the frontend or worker
  to crash-loop without `service_healthy` gates.
- **Why assert artifact SHA-256 from the database against disk?** It detects silent corruption,
  path traversal, and stale artifacts — the storage contract is as important as the analysis.
- **Why keep secrets out of reports, not just HTTP responses?** Reports are downloadable artifacts
  that outlive the request; if untrusted commit text is written to disk unverified, redacting only
  the live API response is insufficient.
