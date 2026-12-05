# GhostForge AI - local dev launcher (Windows PowerShell)
# Starts: Docker infra (postgres/redis/qdrant) + FastAPI :8000 + Next.js :3000

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

Write-Host '[1/4] Docker Desktop + infra...' -ForegroundColor Cyan
Start-Process 'C:\Program Files\Docker\Docker\Docker Desktop.exe' -ErrorAction SilentlyContinue
$elapsed = 0
while ($elapsed -lt 120) {
    Start-Sleep -Seconds 3
    $elapsed += 3
    $ok = docker info --format 'ok' 2>$null
    if ($ok -eq 'ok') { break }
}
if ($ok -ne 'ok') { throw 'Docker did not start' }

Push-Location $Root
docker compose up -d postgres redis qdrant | Out-Null
Pop-Location
Write-Host '      postgres / redis / qdrant up' -ForegroundColor Green

Write-Host '[2/4] FastAPI backend on :8000...' -ForegroundColor Cyan
$env:PYTHONIOENCODING = 'utf-8'
$BackendParams = @{
    FilePath               = Join-Path $Root 'backend\.venv\Scripts\python.exe'
    ArgumentList           = '-m', 'uvicorn', 'app.main:app', '--host', '0.0.0.0', '--port', '8000'
    WorkingDirectory       = Join-Path $Root 'backend'
    WindowStyle            = 'Hidden'
    RedirectStandardOutput = Join-Path $LogDir 'backend-stdout.log'
    RedirectStandardError  = Join-Path $LogDir 'backend-stderr.log'
}
Start-Process @BackendParams

$ok = $false
foreach ($i in 1..30) {
    Start-Sleep -Seconds 2
    try {
        $h = Invoke-RestMethod 'http://127.0.0.1:8000/api/v1/health' -TimeoutSec 3
        if ($h.status -eq 'healthy') { $ok = $true; break }
    } catch {}
}
if (-not $ok) { throw 'Backend failed to become healthy. See logs\backend-stderr.log' }
Write-Host '      API healthy' -ForegroundColor Green

Write-Host '[3/4] Next.js frontend on :3000...' -ForegroundColor Cyan
$FrontendParams = @{
    FilePath         = 'cmd.exe'
    ArgumentList     = '/c', 'npm run dev > ..\logs\frontend-stdout.log 2>&1'
    WorkingDirectory = Join-Path $Root 'frontend'
    WindowStyle      = 'Hidden'
}
Start-Process @FrontendParams

$ok = $false
foreach ($i in 1..30) {
    Start-Sleep -Seconds 2
    try {
        $r = Invoke-WebRequest 'http://localhost:3000' -UseBasicParsing -TimeoutSec 3
        if ($r.StatusCode -eq 200) { $ok = $true; break }
    } catch {}
}
if (-not $ok) { throw 'Frontend failed to start. See logs\frontend-stdout.log' }
Write-Host '      UI ready' -ForegroundColor Green

Write-Host '[4/4] Done.' -ForegroundColor Cyan
Write-Host '  Frontend : http://localhost:3000'
Write-Host '  API      : http://127.0.0.1:8000'
Write-Host '  Browser  : http://localhost:3000/browser'
Write-Host ''
Write-Host '  Account  : Sign in with your registered credentials or visit /register'
Write-Host '  Logs     : logs\backend-stderr.log, logs\frontend-stdout.log'
