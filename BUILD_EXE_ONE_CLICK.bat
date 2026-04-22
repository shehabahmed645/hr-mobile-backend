@echo off
setlocal
cd /d "%~dp0"

REM === Find Python ===
set "PY="
for %%P in (python py) do (
  where %%P >nul 2>nul && (set "PY=%%P" & goto :found)
)
if exist "%LocalAppData%\Programs\Python\Python311\python.exe" set "PY=%LocalAppData%\Programs\Python\Python311\python.exe"
if exist "%LocalAppData%\Programs\Python\Python312\python.exe" set "PY=%LocalAppData%\Programs\Python\Python312\python.exe"
if exist "%ProgramFiles%\Python311\python.exe" set "PY=%ProgramFiles%\Python311\python.exe"
if exist "%ProgramFiles%\Python312\python.exe" set "PY=%ProgramFiles%\Python312\python.exe"
:found
if "%PY%"=="" (
  echo Python not found. Install Python 3.11+ then run again.
  pause
  exit /b 1
)

echo Using Python: %PY%

REM === Create venv for building ===
if not exist ".venv_build" (
  "%PY%" -m venv .venv_build
)
call ".venv_build\Scripts\activate.bat"

python -m pip install --upgrade pip
python -m pip install -r requirements.txt pyinstaller

REM === Build EXE ===
set "APPNAME=HR System pro GH.L.E"
pyinstaller --noconfirm --clean --windowed ^
  --name "%APPNAME%" ^
  --icon "assets\app.ico" ^
  --add-data "assets;assets" ^
  main.py

echo.
echo Done. EXE is in: dist\%APPNAME%\%APPNAME%.exe
echo You can create a desktop shortcut by running CREATE_DESKTOP_SHORTCUT.bat (and point it to the EXE if you want).
pause
