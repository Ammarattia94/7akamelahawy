# One-time: registers the Windows scheduled task that keeps the reel queue full.
# Runs at logon and every 6 hours while you are logged in; a missed run starts as soon as the
# PC is on again. Remove it with:  Unregister-ScheduledTask -TaskName "hakam-bot queue"
$ErrorActionPreference = "Stop"
$script = Join-Path $PSScriptRoot "keep_queue_full.ps1"
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`""
$every6h = New-ScheduledTaskTrigger -Once -At (Get-Date).Date.AddHours(9) `
    -RepetitionInterval (New-TimeSpan -Hours 6)
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 1)
Register-ScheduledTask -TaskName "hakam-bot queue" -Action $action -Trigger $every6h, $logon `
    -Settings $settings -Description "حكم القهاوي: prepare reels ahead and push them to GitHub" -Force | Out-Null
Write-Output "Scheduled task 'hakam-bot queue' installed."
