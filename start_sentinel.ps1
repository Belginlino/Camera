<#
.SYNOPSIS
    Production launcher for Sentinel NVR with automatic process recovery.
.DESCRIPTION
    Starts FastAPI (serving both the REST/WebSocket API and built React PWA)
    on 0.0.0.0:8000 and automatically restarts it if it exits unexpectedly.
#>

$ErrorActionPreference = "Stop"
$RootDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $RootDir

$LogDir = Join-Path $RootDir "data\logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

$PythonExe = Join-Path $RootDir ".venv\Scripts\uvicorn.exe"
$env:PYTHONPATH = Join-Path $RootDir "backend"

Write-Host "Starting Sentinel NVR on http://0.0.0.0:8000 (Ctrl+C to stop)..." -ForegroundColor Green

while ($true) {
    $Timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -Path (Join-Path $LogDir "launcher.log") -Value "[$Timestamp] Launching uvicorn..."
    try {
        & $PythonExe app.main:app --host 0.0.0.0 --port 8000
    } catch {
        $ErrTime = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
        Add-Content -Path (Join-Path $LogDir "launcher.log") -Value "[$ErrTime] Process error: $_"
    }
    Write-Host "Sentinel NVR exited. Restarting in 5 seconds..." -ForegroundColor Yellow
    Start-Sleep -Seconds 5
}
