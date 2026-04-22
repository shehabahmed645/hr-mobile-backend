# Build_EXE_Optimized.ps1
# يبني ملف EXE لبرنامج HR مع تقليل استهلاك المساحة (بدون pip cache) + نصائح لنقل ملفات البناء إلى درايف فيه مساحة

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

Write-Host "=== HR EXE Builder (Optimized) ===" -ForegroundColor Cyan
Write-Host "Project: $root" -ForegroundColor Gray

# مهم: لو عندك D: أو E: فيه مساحة، انسخ المشروع هناك وشغل السكربت من هناك لتفادي امتلاء C:
# مثال: D:\HR_Windows_App\  ثم شغل: powershell -ExecutionPolicy Bypass -File .\Build_EXE_Optimized.ps1

# تعطيل كاش pip لتقليل المساحة
$env:PIP_NO_CACHE_DIR = "1"
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"

# حاول تستخدم TEMP على درايف فيه مساحة لو موجود (اختياري)
# $env:TEMP = "D:\TEMP"
# $env:TMP  = "D:\TEMP"

# Create venv if missing
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating venv..." -ForegroundColor Yellow
    py -m venv .venv
}

$pyExe = Join-Path $root ".venv\Scripts\python.exe"

Write-Host "Upgrading pip (no cache)..." -ForegroundColor Yellow
& $pyExe -m pip install --no-cache-dir --upgrade pip

Write-Host "Installing requirements (no cache)..." -ForegroundColor Yellow
& $pyExe -m pip install --no-cache-dir -r requirements.txt

Write-Host "Installing PyInstaller (no cache)..." -ForegroundColor Yellow
& $pyExe -m pip install --no-cache-dir PyInstaller

# Build EXE
# onedir أفضل للاستقرار وأقل مشاكل من onefile
$addData = "assets\*;assets"

Write-Host "Building EXE..." -ForegroundColor Yellow
& $pyExe -m PyInstaller --noconfirm --clean --windowed --name HRApp `
  --icon "assets\icon.ico" `
  --add-data $addData `
  "main.py"

Write-Host ""
Write-Host "Done ✅" -ForegroundColor Green
Write-Host "EXE location: dist\HRApp\HRApp.exe" -ForegroundColor Cyan
Write-Host "Tip: You can copy the whole dist\HRApp folder anywhere and run HRApp.exe" -ForegroundColor Gray
Pause
