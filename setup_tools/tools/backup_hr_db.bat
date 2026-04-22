@echo off
setlocal enabledelayedexpansion

set SRC=%LOCALAPPDATA%\HRApp\hr.db
set DST=%USERPROFILE%\Documents\HR System Backups
if not exist "%DST%" mkdir "%DST%"

if not exist "%SRC%" (
  echo لم يتم العثور على قاعدة البيانات: "%SRC%"
  echo تأكد انك شغلت البرنامج مرة واحدة على الاقل.
  pause
  exit /b 1
)

for /f "tokens=1-4 delims=/ " %%a in ("%date%") do (
  set d1=%%a
  set d2=%%b
  set d3=%%c
  set d4=%%d
)

for /f "tokens=1-3 delims=:." %%a in ("%time%") do (
  set t1=%%a
  set t2=%%b
  set t3=%%c
)

set TS=%date:~-4%-%date:~3,2%-%date:~0,2%_%t1%-%t2%
set OUT=%DST%\hr_db_backup_%TS%.db

copy /y "%SRC%" "%OUT%"
echo تم عمل نسخة احتياطية:
echo "%OUT%"
pause
