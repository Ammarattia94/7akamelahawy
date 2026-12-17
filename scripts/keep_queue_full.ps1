# Runs on this PC (Transfermarkt refuses GitHub's servers, not home connections).
# Tops queue/ up to 15 ready episodes (about 5 days at 3 reels a day) and pushes them to
# GitHub; the cloud then renders and posts from the queue. Started by the Windows scheduled
# task "hakam-bot queue" (see scripts/install_task.ps1). Log: cache/queue_task.log
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
New-Item -ItemType Directory -Force cache | Out-Null
$log = Join-Path $root "cache/queue_task.log"
function Write-Log($msg) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm') $msg" | Add-Content -Encoding utf8 $log }

Write-Log "start"
if ((Test-Path .git/rebase-merge) -or (Test-Path .git/rebase-apply)) { git rebase --abort 2>&1 | Out-Null; Write-Log "undid a stuck rebase" }
git pull --rebase --autostash --quiet 2>&1 | ForEach-Object { Write-Log "git: $_" }
$env:PYTHONPATH = "src"
if ((Select-String -LiteralPath 'config.yaml' -Pattern '^  format: cafe' -Quiet) -and
    !(Select-String -LiteralPath 'config.yaml' -Pattern '^  games:.*"who"' -Quiet)) {
    Write-Log "Cafe schedule active. Legacy player refill skipped."
    exit 0
}
$env:PYTHONIOENCODING = "utf-8"
python -m hakam prepare --count 20 2>&1 | ForEach-Object { Write-Log "$_" }
git add queue state players.yaml assets/crests 2>&1 | Out-Null
$changes = git status --porcelain queue state players.yaml assets/crests
if ($changes) {
    git commit --quiet -m "queue: episodes prepared on the PC" 2>&1 | Out-Null
    for ($i = 0; $i -lt 5; $i++) {
        git pull --rebase --autostash --quiet 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { git rebase --abort 2>&1 | Out-Null; git pull --rebase --autostash -X theirs --quiet 2>&1 | Out-Null }
        git push --quiet 2>&1 | ForEach-Object { Write-Log "push: $_" }
        if ($LASTEXITCODE -eq 0) { Write-Log "pushed"; break }
        Start-Sleep -Seconds 20
    }
} else {
    Write-Log "queue already full"
}
