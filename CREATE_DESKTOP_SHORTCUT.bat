@echo off
setlocal
cd /d "%~dp0"
set "TARGET=%~dp0RUN_APP.bat"
set "ICON=%~dp0assets\app.ico"
set "NAME=HR System Pro"
set "DESKTOP=%USERPROFILE%\Desktop"
set "LNK=%DESKTOP%\%NAME%.lnk"
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$ws = New-Object -ComObject WScript.Shell; $s = $ws.CreateShortcut('%LNK%');" ^
  "$s.TargetPath = '%TARGET%'; $s.WorkingDirectory = '%~dp0';" ^
  "if (Test-Path '%ICON%') { $s.IconLocation = '%ICON%' };" ^
  "$s.Save();"
echo Done: %LNK%
pause
