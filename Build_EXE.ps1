$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

# Create venv if missing
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    py -m venv .venv
}

# Install deps
$pyExe = Join-Path $root ".venv\Scripts\python.exe"
& $pyExe -m pip install -r requirements.txt
& $pyExe -m pip install pyinstaller

# Build EXE (Windows 10/11 x64)
# Notes:
# - assets are bundled via --add-data
# - --windowed hides console
$addData = "assets\*;assets"

& $pyExe -m PyInstaller --noconfirm --clean --windowed --name HRApp `
  --icon "assets\icon.ico" `
  --add-data $addData `
  "main.py"

Write-Host "Done. EXE is in dist\HRApp\HRApp.exe"
