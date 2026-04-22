@echo off
setlocal

REM 1) Build EXE (onedir) باستخدام السكربت الموجود بالمشروع
if not exist "Build_EXE_Optimized.bat" (
  echo لم يتم العثور على Build_EXE_Optimized.bat داخل فولدر المشروع.
  echo انسخ هذه الحزمة داخل فولدر المشروع بجوار main.py
  pause
  exit /b 1
)

call Build_EXE_Optimized.bat

REM 2) تأكد من وجود EXE
if not exist "dist\HR System Pro\HR System Pro.exe" (
  echo لم يتم العثور على dist\HR System Pro\HR System Pro.exe
  echo البناء لم يكتمل.
  pause
  exit /b 1
)

REM 3) جهّز فولدر Installer
set INST=installer
if exist "%INST%" rmdir /s /q "%INST%"
mkdir "%INST%"
mkdir "%INST%\assets"
mkdir "%INST%\tools"

copy /y "dist\HR System Pro\HR System Pro.exe" "%INST%\HR System Pro.exe" >nul

if exist "assets" (
  xcopy "assets\*" "%INST%\assets\" /E /I /H /Y >nul
)

copy /y "HR_System_InnoSetup.iss" "%INST%\HR_System_InnoSetup.iss" >nul
copy /y "tools\backup_hr_db.bat" "%INST%\tools\backup_hr_db.bat" >nul
copy /y "tools\install_backup_task.ps1" "%INST%\tools\install_backup_task.ps1" >nul

REM 4) Compile Inno Setup لو موجود
set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist %ISCC% (
  echo Compiling installer...
  pushd "%INST%"
  %ISCC% "HR_System_InnoSetup.iss"
  popd
  echo.
  echo تم إنشاء ملف التثبيت في:
  echo %CD%\%INST%\output\HR_System_Pro_Setup.exe
) else (
  echo Inno Setup غير مثبت (ISCC.exe غير موجود).
  echo افتح ملف installer\HR_System_InnoSetup.iss داخل Inno Setup واضغط Compile.
)

pause
