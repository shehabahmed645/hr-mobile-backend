@echo off
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"

REM ========= Find Python =========
set "PYEXE="

if exist "venv\Scripts\python.exe" set "PYEXE=%CD%\venv\Scripts\python.exe"
if "%PYEXE%"=="" ( where py >nul 2>&1 && set "PYEXE=py" )
if "%PYEXE%"=="" ( where python >nul 2>&1 && set "PYEXE=python" )

if "%PYEXE%"=="" (
  for %%P in (
    "%LocalAppData%\Programs\Python\Python311\python.exe"
    "%LocalAppData%\Programs\Python\Python312\python.exe"
    "%LocalAppData%\Programs\Python\Python310\python.exe"
    "%ProgramFiles%\Python311\python.exe"
    "%ProgramFiles%\Python312\python.exe"
    "%ProgramFiles%\Python310\python.exe"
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
  echo Install Python 3.10+ from python.org then run BUILD_EXE.bat again.
  echo.
  pause
  exit /b 1
)

REM ========= Ensure venv =========
if not exist "venv\Scripts\python.exe" (
  echo [INFO] Creating virtual environment...
  "%PYEXE%" -m venv venv
  if errorlevel 1 (
    echo [ERROR] Failed to create venv.
    pause
    exit /b 1
  )
)

call "venv\Scripts\activate.bat"
python -m pip install --upgrade pip >nul 2>&1
python -m pip install -r requirements.txt
python -m pip install pyinstaller

set "APPNAME=HR_System_pro_GHLE"
set "ICON=assets\app.ico"
if not exist "%ICON%" set "ICON="

echo.
echo [INFO] Building EXE... (this may take a few minutes)
if "%ICON%"=="" (
  pyinstaller --noconfirm --clean --onefile --windowed --name "%APPNAME%" main.py
) else (
  pyinstaller --noconfirm --clean --onefile --windowed --icon "%ICON%" --name "%APPNAME%" main.py
)

echo.
echo [DONE] EXE created in: dist\%APPNAME%.exe
pause
