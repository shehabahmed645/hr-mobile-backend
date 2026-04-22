\
@echo off
chcp 65001 >nul
setlocal ENABLEDELAYEDEXPANSION
title HR System Pro EXE Build (Auto)

cd /d "%~dp0"

echo ============================================
echo   HR System Pro - Build EXE (Auto)
echo ============================================
echo.

REM Create venv if not exists
if not exist ".venv\Scripts\python.exe" (
  echo [1/5] Creating virtual environment...
  py -3.11 -m venv .venv 2>nul
  if errorlevel 1 (
    python -m venv .venv
  )
)

if not exist ".venv\Scripts\python.exe" (
  echo.
  echo ERROR: Failed to create .venv. Make sure Python is installed.
  echo You can install Python 3.11 from python.org then run this again.
  pause
  exit /b 1
)

echo [2/5] Upgrading pip...
call ".venv\Scripts\python.exe" -m pip install --upgrade pip --no-warn-script-location

echo [3/5] Installing requirements (including PyInstaller)...
call ".venv\Scripts\python.exe" -m pip install -r requirements.txt --no-warn-script-location
python -m pip install --upgrade PyInstaller

echo [4/5] Building EXE via PyInstaller...
REM Clean previous build outputs
if exist build rmdir /s /q build >nul 2>&1
if exist dist  rmdir /s /q dist  >nul 2>&1

REM Use python -m PyInstaller to guarantee it runs from the venv
call ".venv\Scripts\python.exe" -m PyInstaller ^
  --noconfirm ^
  --onedir ^
  --windowed ^
  --name "HR System Pro" ^
  --icon "assets\icon.ico" ^
  --add-data "assets;assets" ^
  --hidden-import=ui_splash_login ^
  --hidden-import=ui_main ^
  --hidden-import=theme ^
  --hidden-import=importers ^
  --hidden-import=services ^
  --hidden-import=models ^
  --hidden-import=db ^
  main.py

if errorlevel 1 (
  echo.
  echo ERROR: Build failed. Scroll up for details.
  pause
  exit /b 1
)

echo.
echo [5/5] Done!
echo EXE folder:
echo   %cd%\dist\HR System Pro
echo EXE:
echo   %cd%\dist\HR System Pro\HR System Pro.exe
echo.

echo Opening dist folder...
start "" "%cd%\dist\HR System Pro"
echo.
pause
endlocal