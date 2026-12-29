# Run all backend, frontend, and end-to-end checks from the repository root.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$backend = Join-Path $root 'backend'
$frontend = Join-Path $root 'frontend'
$venv = Join-Path $backend '.venv'

function Invoke-Check {
    param([string[]]$Command)
    & ($Command[0]) @($Command[1..($Command.Length - 1)])
    if ($LASTEXITCODE -ne 0) {
        throw "Check failed (exit $LASTEXITCODE): $($Command -join ' ')"
    }
}

if (-not (Test-Path $venv)) {
    py -3.12 -m venv $venv
}
$python = Join-Path $venv 'Scripts\python.exe'
Invoke-Check @($python, '-m', 'pip', 'install', '-q', '-e', "$backend[dev]")

Push-Location $backend
try {
    Invoke-Check @($python, '-m', 'ruff', 'check', '.')
    Invoke-Check @($python, '-m', 'ruff', 'format', '--check', '.')
    Invoke-Check @($python, '-m', 'mypy', 'app')
    Invoke-Check @($python, '-m', 'pytest')
} finally {
    Pop-Location
}

Push-Location $frontend
try {
    if (-not (Test-Path (Join-Path $frontend 'node_modules'))) {
        Invoke-Check @('npm.cmd', 'install')
    }
    Invoke-Check @('npm.cmd', 'run', 'lint')
    Invoke-Check @('npm.cmd', 'run', 'typecheck')
    Invoke-Check @('npm.cmd', 'test')
    Invoke-Check @('npm.cmd', 'run', 'build')
    Invoke-Check @('npm.cmd', 'run', 'test:e2e')
} finally {
    Pop-Location
}

Write-Host 'All CodeDNA checks passed.'
