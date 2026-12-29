# Development Guide

## Prerequisites

- Python 3.12+
- Node.js 22+ and npm 10+
- Git 2.37+
- Docker Desktop / Docker Engine 24+ (optional for local runs)

## Initial setup

```powershell
# Windows PowerShell, from the CodeDNA root
py -3.12 -m venv backend\.venv
backend\.venv\Scripts\python -m pip install -e "backend[dev]"
cd frontend
npm install
```

```bash
# Linux / macOS
python3.12 -m venv backend/.venv
backend/.venv/bin/python -m pip install -e "backend[dev]"
(cd frontend && npm install)
```

## Checks

Run everything with `./scripts/check.ps1` or `./scripts/check.sh`, or individually:

```powershell
Push-Location backend
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m ruff format --check .
.\.venv\Scripts\python -m mypy app
.\.venv\Scripts\python -m pytest
Pop-Location

Push-Location frontend
npm run lint
npm run typecheck
npm test
npm run build
npx playwright install chromium  # once per machine
npm run test:e2e
Pop-Location
```

End-to-end tests boot a real FastAPI backend with a generated Git history and the built frontend
via `vite preview`; see [system-integration.md](system-integration.md) for the harness details.

Docker stack:

```powershell
Copy-Item .env.example .env
docker compose -f infra/docker-compose.yml up --build
```

## Code standards

- Type hints on all backend functions and strict TypeScript on the frontend.
- Small functions, explicit data structures, no hidden global state.
- Structured logging; never log secrets or raw untrusted file contents.
- Pydantic schemas at API boundaries; SQLAlchemy models for persistence.
- Tests accompany every feature; regressions must be fixed before committing.

## Git and milestone workflow

- `main` stays in a working state.
- One conventional commit per milestone (`chore:`, `feat:`, `test:`, `docs:`, `release:`).
- Before committing: run all checks, review `git diff`, and verify no secrets, virtualenvs,
  `node_modules`, or generated artifacts are staged.
- No force-push, no history rewriting, and no pushing to a remote without explicit authorization.

## Learning notes (M0)

- **Configuration as a typed boundary:** `pydantic-settings` turns environment variables into a
  validated object once, so invalid settings fail immediately instead of surfacing as obscure
  runtime errors.
- **Dependency injection:** `create_app(settings)` makes the FastAPI app testable with isolated
  configuration instead of relying on module-global side effects.
- **Structured logging:** JSON logs let you filter a single analysis run by `analysis_run_id` across
  API and worker processes.
