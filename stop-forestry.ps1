# LinLuZhiJian stopper. Kills only the backend/frontend processes recorded by the launcher.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$logDir = Join-Path $root "backend\data\launcher-logs"

foreach ($name in "backend.pid", "frontend.pid") {
    $pidFile = Join-Path $logDir $name
    if (Test-Path $pidFile) {
        $procId = Get-Content $pidFile -ErrorAction SilentlyContinue
        if ($procId -match '^\d+$') {
            $proc = Get-Process -Id ([int]$procId) -ErrorAction SilentlyContinue
            if ($proc) {
                # Kill the recorded process and its children (e.g. vite's node child).
                $children = Get-CimInstance Win32_Process -Filter "ParentProcessId=$procId" -ErrorAction SilentlyContinue
                Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
                foreach ($child in $children) { Stop-Process -Id $child.ProcessId -Force -ErrorAction SilentlyContinue }
                Write-Host "Stopped $name (pid $procId)."
            } else {
                Write-Host "$name process is not running."
            }
        }
        Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
    } else {
        Write-Host "No $name found (app not started by launcher?)."
    }
}
Write-Host "Done."
