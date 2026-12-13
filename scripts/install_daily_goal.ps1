# PC scheduler for the new game only. No manual tokens or automation sessions.
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = (Get-Command python.exe).Source
$script = Join-Path $PSScriptRoot 'daily_goal.py'
$action = New-ScheduledTaskAction -Execute $python.Replace('python.exe','pythonw.exe') -Argument ('-X utf8 "' + $script + '"') -WorkingDirectory $root
$logon = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
$timer = New-ScheduledTaskTrigger -Once -At ((Get-Date).Date.AddHours(9)) -RepetitionInterval (New-TimeSpan -Minutes 15)
$opts = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 90)
$name = 'Hakam - daily animated goal'
if (-not (Test-Path -LiteralPath ($python.Replace('python.exe','pythonw.exe')))) { throw 'Missing Python windowless launcher' }
if (-not (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue)) {
    Register-ScheduledTask -TaskName $name -Action $action -Trigger $timer,$logon -Settings $opts -Description 'One goal quiz from 09:00 Cairo with private Telegram approval. Retry pending work every 15 minutes.' | Out-Null
}
Get-ScheduledTask -TaskName $name | Select-Object TaskName,State
Get-ScheduledTaskInfo -TaskName $name | Select-Object NextRunTime,LastTaskResult | Format-List
