# Run all backend and frontend checks from the repository root.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venv = Join-Path $backend '.venv'

if (-not (Test-Path $venv)) {
    py -3.12 -m venv $venv
}
$python = Join-Path $venv 'Scripts\python.exe'
& $python -m pip install -q -e "$backend[dev]"

Push-Location $backend
try {
    & $python -m ruff check .
    & $python -m ruff format --check .
    & $python -m mypy app
    & $python -m pytest
} finally {
    Pop-Location
}

Push-Location $frontend
try {
    if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
        npm install
    }
    npm run lint
    npm run typecheck
    npm test
    npm run build
} finally {
    Pop-Location
}

Write-Host 'All CodeDNA checks passed.'
