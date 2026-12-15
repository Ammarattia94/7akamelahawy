$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot)
$env:PYTHONUTF8 = '1'
$env:PYTHONPATH = 'src'
$env:GIT_TERMINAL_PROMPT = '0'
$env:Path = "$env:APPDATA\npm;$env:Path"
New-Item -ItemType Directory -Force out/daily | Out-Null
$log = "out/daily/run-$(Get-Date -Format yyyy-MM-dd).log"
$python = (Get-Command python.exe).Source
$job = Start-Process -FilePath $python -ArgumentList '-u scripts/daily_production.py daily --deploy' -WindowStyle Hidden -Wait -PassThru -RedirectStandardOutput $log -RedirectStandardError "$log.err"
exit $job.ExitCode
