# ZhiLinJingWei local launcher.
# Uses the project's own Python venv and node_modules; no Docker/PostgreSQL required.
# ASCII-only on purpose: Windows PowerShell 5.1 reads BOM-less .ps1 files as ANSI.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root "backend"
$frontend = Join-Path $root "frontend"
$python = Join-Path $root ".venv\Scripts\python.exe"
$node = (Get-Command node -ErrorAction SilentlyContinue).Source
$viteEntry = Join-Path $frontend "node_modules\vite\bin\vite.js"
$logDir = Join-Path $backend "data\launcher-logs"
$backendPort = 8000

if (-not (Test-Path $python)) { throw "Project Python environment not found: $python. Run: py -3.11 -m venv .venv, then .venv\Scripts\python.exe -m pip install -r backend\requirements.txt" }
if (-not (Test-Path $viteEntry)) { throw "Frontend dependencies not found: $viteEntry. Run: pnpm install (or npm install) inside frontend\." }
if (-not $node) { throw "Node.js not found in PATH. Install Node.js 22+ first." }

$env:FORESTRY_DATABASE_URL = "sqlite+pysqlite:///./data/forestry.db"
$env:FORESTRY_SECRET_KEY = "local-forestry-development-secret-key-2026"
$env:FORESTRY_CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
$env:FORESTRY_UPLOAD_DIR = "./data/uploads"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null

Push-Location $backend
try {
    $migration = Start-Process -WindowStyle Hidden -FilePath $python -ArgumentList @("-m", "alembic", "upgrade", "head") -WorkingDirectory $backend -Wait -PassThru -RedirectStandardOutput (Join-Path $logDir "migration.log") -RedirectStandardError (Join-Path $logDir "migration-error.log")
    if ($migration.ExitCode -ne 0) { throw "Database migration failed. See backend\data\launcher-logs\migration-error.log" }
    $seed = Start-Process -WindowStyle Hidden -FilePath $python -ArgumentList @("-m", "app.seed") -WorkingDirectory $backend -Wait -PassThru -RedirectStandardOutput (Join-Path $logDir "seed.log") -RedirectStandardError (Join-Path $logDir "seed-error.log")
    if ($seed.ExitCode -ne 0) { throw "Database seed failed. See backend\data\launcher-logs\seed-error.log" }
} finally {
    Pop-Location
}

function Test-Listening($port) {
    return $null -ne (Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue)
}

# True when the thing listening on $port is THIS app (identified by markers), not some other program.
function Test-OurBackend($port) {
    try {
        $health = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$port/health" -TimeoutSec 3
        return ($health.Content -match '"app"')
    } catch { return $false }
}

function Test-OurFrontend($port) {
    try {
        $page = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$port/" -TimeoutSec 3
        return ($page.Content -match 'ZhiLinJingWei')
    } catch { return $false }
}

function Get-FreePort([int]$start) {
    $port = $start
    while (Test-Listening $port) { $port++ }
    return $port
}

# --- Backend ---
if (Test-Listening $backendPort) {
    if (-not (Test-OurBackend $backendPort)) {
        throw "Port $backendPort is occupied by another program. Stop that program first, then start this app again."
    }
    Write-Host "Backend already running on port $backendPort."
} else {
    $proc = Start-Process -WindowStyle Hidden -FilePath $python -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$backendPort") -WorkingDirectory $backend -PassThru -RedirectStandardOutput (Join-Path $logDir "backend.log") -RedirectStandardError (Join-Path $logDir "backend-error.log")
    Set-Content -Path (Join-Path $logDir "backend.pid") -Value $proc.Id
}

# --- Frontend ---
$frontendPort = 5173
if (Test-Listening $frontendPort) {
    if (-not (Test-OurFrontend $frontendPort)) {
        # Port is taken by an unrelated program (another vite dev server, etc.); use the next free port.
        $frontendPort = Get-FreePort 5174
        Write-Host "Port 5173 was busy with another program; using port $frontendPort for the frontend."
    }
}
if (-not (Test-Listening $frontendPort)) {
    $proc = Start-Process -WindowStyle Hidden -FilePath $node -ArgumentList @("`"$viteEntry`"", "--host", "127.0.0.1", "--port", "$frontendPort", "--strictPort") -WorkingDirectory $frontend -PassThru -RedirectStandardOutput (Join-Path $logDir "frontend.log") -RedirectStandardError (Join-Path $logDir "frontend-error.log")
    Set-Content -Path (Join-Path $logDir "frontend.pid") -Value $proc.Id
}

# --- Wait for backend readiness ---
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    try {
        Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$backendPort/ready" -TimeoutSec 2 | Out-Null
        $ready = $true
        break
    } catch { Start-Sleep -Seconds 1 }
}
if (-not $ready) { Write-Host "Warning: backend did not answer /ready within 30s. See backend\data\launcher-logs\backend-error.log" }

Start-Process "http://localhost:$frontendPort"
Write-Host "ZhiLinJingWei: frontend http://localhost:$frontendPort | API docs http://localhost:$backendPort/api/docs"
Write-Host "Default account: admin / Forestry@2026"
