@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set "APP_BASE=%~dp0"
set "PYTHONPATH=%APP_BASE%;%APP_BASE%plugins;%APP_BASE%plugins\advanced_attendance;%APP_BASE%plugins\attendance_daily;%PYTHONPATH%"

REM ============================================================
REM  Stable launcher that avoids long-path install issues on Windows
REM  - Creates venv in a SHORT path under LocalAppData (or TEMP fallback)
REM  - Installs requirements once, then runs main.py from this folder
REM ============================================================

REM ========= Find Python =========
set "PYEXE="

REM 1) Try Python Launcher (py)
where py >nul 2>&1 && set "PYEXE=py"

REM 2) Try python on PATH
if "%PYEXE%"=="" (
  where python >nul 2>&1 && set "PYEXE=python"
)

REM 3) Common install locations
if "%PYEXE%"=="" (
  for %%P in (
    "%LocalAppData%\Programs\Python\Python311\python.exe"
    "%LocalAppData%\Programs\Python\Python312\python.exe"
    "%LocalAppData%\Programs\Python\Python310\python.exe"
    "%ProgramFiles%\Python311\python.exe"
    "%ProgramFiles%\Python312\python.exe"
    "%ProgramFiles%\Python310\python.exe"
    "%ProgramFiles(x86)%\Python311\python.exe"
    "%ProgramFiles(x86)%\Python312\python.exe"
    "%ProgramFiles(x86)%\Python310\python.exe"
  ) do (
    if exist "%%~P" (
      set "PYEXE=%%~P"
      goto :PY_FOUND
    )
  )
)

:PY_FOUND
if "%PYEXE%"=="" (
  echo.
  echo [ERROR] Python is not installed or not found.
  echo Install Python 3.10+ from python.org then run RUN_ME.bat again.
  echo.
  pause
  exit /b 1
)

REM ========= Pick SHORT venv path =========
set "VENV_DIR=%LocalAppData%\HRSystemPro\venv"
if not exist "%LocalAppData%\HRSystemPro" (
  mkdir "%LocalAppData%\HRSystemPro" >nul 2>&1
)

REM Fallback if LocalAppData is not writable
mkdir "%VENV_DIR%" >nul 2>&1
if errorlevel 1 (
  set "VENV_DIR=%TEMP%\HRSystemPro_venv"
  mkdir "%VENV_DIR%" >nul 2>&1
)

set "VENV_PY=%VENV_DIR%\Scripts\python.exe"

REM ========= Create venv (first run only) =========
if not exist "%VENV_PY%" (
  echo [INFO] Creating virtual environment in: %VENV_DIR%
  "%PYEXE%" -m venv "%VENV_DIR%"
  if errorlevel 1 (
    echo [ERROR] Failed to create venv.
    pause
    exit /b 1
  )
)

REM ========= Install requirements =========
echo [INFO] Installing requirements (first run may take a few minutes)...
call "%VENV_DIR%\Scripts\activate.bat"

python -m pip install --upgrade pip setuptools wheel >nul 2>&1

REM Use no-cache-dir to reduce install edge cases; keep output visible for diagnostics
python -m pip install --no-cache-dir -r "%~dp0requirements.txt"
if errorlevel 1 (
  echo.
  echo [ERROR] Failed to install requirements.
  echo Tip: If you have antivirus, temporarily disable it and run again.
  echo.
  pause
  exit /b 1
)

REM ========= Run app =========
echo [INFO] Launching app...
python "%~dp0main.py"

echo.
echo [INFO] App finished or closed.
pause
