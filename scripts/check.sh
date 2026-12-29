#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND="$ROOT/backend"
FRONTEND="$ROOT/frontend"
VENV="$BACKEND/.venv"

if [[ ! -d "$VENV" ]]; then
    python3.12 -m venv "$VENV"
fi
"$VENV/bin/python" -m pip install -q -e "$BACKEND[dev]"

(
    cd "$BACKEND"
    "$VENV/bin/python" -m ruff check .
    "$VENV/bin/python" -m ruff format --check .
    "$VENV/bin/python" -m mypy app
    "$VENV/bin/python" -m pytest
)

(
    cd "$FRONTEND"
    if [[ ! -d node_modules ]]; then npm install; fi
    npm run lint
    npm run typecheck
    npm test
    npm run build
    npm run test:e2e
)

echo "All CodeDNA checks passed."
