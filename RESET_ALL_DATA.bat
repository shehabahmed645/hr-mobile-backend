@echo off
setlocal
cd /d "%~dp0"
echo This will delete local database files (start fresh).
echo.

REM local portable db
if exist "hr.db" del /f /q "hr.db"
if exist "hr.db-shm" del /f /q "hr.db-shm"
if exist "hr.db-wal" del /f /q "hr.db-wal"

REM appdata db
set "APPDATA_DB=%LOCALAPPDATA%\HRApp\hr.db"
if exist "%APPDATA_DB%" del /f /q "%APPDATA_DB%"
if exist "%APPDATA_DB%-shm" del /f /q "%APPDATA_DB%-shm"
if exist "%APPDATA_DB%-wal" del /f /q "%APPDATA_DB%-wal"

echo Done. Next run will create a new empty database.
pause
