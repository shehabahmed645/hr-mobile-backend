$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -m venv .venv
}

$pyExe = Join-Path $root ".venv\Scripts\python.exe"

# Install deps
& $pyExe -m pip install -r requirements.txt

# Smoke test
Write-Host "Running self-test..."
& $pyExe self_test.py

# Run app
& $pyExe main.py
