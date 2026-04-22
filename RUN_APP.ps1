# RUN_APP.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)

Write-Host "===============================" -ForegroundColor Cyan
Write-Host "  HR Windows App - RUNNER" -ForegroundColor Cyan
Write-Host "===============================" -ForegroundColor Cyan

# Use py launcher
$py = Get-Command py -ErrorAction SilentlyContinue
if (-not $py) {
    Write-Host "[ERROR] Python Launcher (py) not found." -ForegroundColor Red
    Write-Host "Install Python 3.11 then run again (check: py -V)." -ForegroundColor Yellow
    Pause
    exit 1
}

# Create venv if missing
if (-not (Test-Path ".\.venv\Scripts\python.exe")) {
    Write-Host "Creating venv..." -ForegroundColor Yellow
    py -m venv .venv
}

$env:PIP_NO_CACHE_DIR="1"
$env:PIP_DISABLE_PIP_VERSION_CHECK="1"

Write-Host "Installing requirements (no cache)..." -ForegroundColor Yellow
& .\.venv\Scripts\python.exe -m pip install --no-cache-dir --upgrade pip
& .\.venv\Scripts\python.exe -m pip install --no-cache-dir -r .\requirements.txt

Write-Host "Running app..." -ForegroundColor Green
& .\.venv\Scripts\python.exe .\main.py

Pause
