# GhostForge AI — Schedule Automated Backups (Windows)
#
# Sets up a scheduled task to run backup-all.sh on a schedule.
# For Linux/macOS, use instead: scripts/schedule-backup.sh
#
# Usage:
#   powershell -File scripts/schedule-backup.ps1                     # Daily at 3 AM
#   powershell -File scripts/schedule-backup.ps1 -Hourly             # Every hour
#   powershell -File scripts/schedule-backup.ps1 -Custom "0 2 * * 0" # Weekly
#   powershell -File scripts/schedule-backup.ps1 -Remove             # Remove task

param(
    [switch]$Hourly,
    [string]$Custom = "",
    [switch]$Remove
)

$taskName = "GhostForge-Backup"
$projectDir = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
$scriptPath = Join-Path $projectDir "scripts\backup-all.sh"
$logPath = Join-Path $projectDir "logs\backup.log"

if ($Remove) {
    Write-Output "Removing scheduled task '$taskName'..."
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Output "✓ Removed"
    exit 0
}

# Determine schedule
if ($Hourly) {
    $trigger = New-ScheduledTaskTrigger -Daily -At "00:00" -RepetitionInterval (New-TimeSpan -Hours 1)
    $label = "hourly"
} elseif ($Custom) {
    # Parse cron-like expression (min hour dom mon dow)
    $parts = $Custom -split ' '
    if ($parts.Count -ne 5) { Write-Error "Custom schedule must be 5 fields: min hour dom mon dow"; exit 1 }
    $hour = [int]$parts[1]
    $trigger = New-ScheduledTaskTrigger -Daily -At "$([string]::Format('{0:D2}:00', $hour))"
    $label = "custom ($Custom)"
} else {
    $trigger = New-ScheduledTaskTrigger -Daily -At "03:00"
    $label = "daily at 3 AM"
}

# Ensure logs directory exists
$null = New-Item -ItemType Directory -Path (Join-Path $projectDir "logs") -Force -ErrorAction SilentlyContinue

# Register the task
$action = New-ScheduledTaskAction -Execute "C:\Program Files\Git\bin\bash.exe" -Argument "-l `"$scriptPath`" >> `"$logPath`" 2>&1"
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable

try {
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings -RunLevel Highest -Force
    Write-Output "✓ Backup scheduled: $label"
    Write-Output "  Task name: $taskName"
    Write-Output "  Logs: $logPath"
    Write-Output ""
    Write-Output "To remove: powershell -File scripts/schedule-backup.ps1 -Remove"
} catch {
    Write-Error "Failed to register task: $_"
    exit 1
}
