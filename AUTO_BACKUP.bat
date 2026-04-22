@echo off
setlocal

REM Auto full backup for HR System (runs without UI)
cd /d "%~dp0\.."

REM Prefer local venv python if available
if exist "venv\Scripts\python.exe" (
  "venv\Scripts\python.exe" "tools\auto_backup.py" >nul 2>nul
  exit /b 0
)

REM Try py launcher
where py >nul 2>nul
if %errorlevel%==0 (
  py -3 "tools\auto_backup.py" >nul 2>nul
  exit /b 0
)

REM Fallback to python in PATH
where python >nul 2>nul
if %errorlevel%==0 (
  python "tools\auto_backup.py" >nul 2>nul
  exit /b 0
)

exit /b 0
