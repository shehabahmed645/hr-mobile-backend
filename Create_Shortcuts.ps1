# Create_Shortcuts.ps1
# يعمل Shortcut على Desktop و Start Menu لبرنامج HR
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$name = "HR System Pro"
$startMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\HR System Pro"
New-Item -ItemType Directory -Force -Path $startMenuDir | Out-Null

# target preference: EXE if built, else RUN_APP.bat
$exe = Join-Path $root "dist\HR System Pro\HR System Pro.exe"
$bat = Join-Path $root "RUN_APP.bat"
$target = $bat
if (Test-Path $exe) { $target = $exe }

$icon = Join-Path $root "assets\app.ico"
if (-not (Test-Path $icon)) { $icon = $null }

$ws = New-Object -ComObject WScript.Shell

function New-Link($linkPath) {
  $lnk = $ws.CreateShortcut($linkPath)
  $lnk.TargetPath = $target
  $lnk.WorkingDirectory = $root
  if ($icon) { $lnk.IconLocation = $icon }
  $lnk.Save()
}

# Desktop shortcut
$desktop = [Environment]::GetFolderPath("Desktop")
New-Link (Join-Path $desktop "$name.lnk")

# Start Menu shortcut
New-Link (Join-Path $startMenuDir "$name.lnk")

Write-Host "Done ✅ Shortcuts created." -ForegroundColor Green
Write-Host "Target: $target"
Pause
