param(
  [switch]$Install,
  [switch]$Uninstall
)

$taskName = "HR System Daily Backup"
$backupBat = Join-Path $PSScriptRoot "backup_hr_db.bat"

if ($Uninstall) {
  try {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop
    Write-Host "تم حذف مهمة النسخ الاحتياطي."
  } catch {
    Write-Host "لم يتم العثور على المهمة أو حدث خطأ: $($_.Exception.Message)"
  }
  exit 0
}

if (-not $Install) {
  Write-Host "استخدم -Install أو -Uninstall"
  exit 1
}

# Create task action
$action = New-ScheduledTaskAction -Execute "cmd.exe" -Argument "/c `"$backupBat`""

# Trigger daily at 21:00
$trigger = New-ScheduledTaskTrigger -Daily -At 9:00PM

# Run as current user
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel LeastPrivilege

$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

try {
  Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
  Write-Host "تم تثبيت مهمة نسخ احتياطي يومية الساعة 9 مساءً."
} catch {
  Write-Host "فشل تثبيت مهمة النسخ الاحتياطي: $($_.Exception.Message)"
}
