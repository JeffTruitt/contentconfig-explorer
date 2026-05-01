# Launches the ContentConfig Explorer with a local web server so the live
# Data Component API calls work (file:// origin is blocked by CORS).
#
# Usage: right-click this file -> Run with PowerShell, or from a terminal:
#   powershell -ExecutionPolicy Bypass -File start.ps1

$ErrorActionPreference = 'Stop'
$port = 8765
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting local web server on http://localhost:$port" -ForegroundColor Cyan
Write-Host "Serving from: $here" -ForegroundColor DarkGray
Write-Host "Press Ctrl+C in this window to stop." -ForegroundColor DarkGray

# Open the browser after a short delay so the server has time to come up
Start-Job -ScriptBlock {
    param($p)
    Start-Sleep -Seconds 1
    Start-Process "http://localhost:$p/index.html"
} -ArgumentList $port | Out-Null

Set-Location $here
python -m http.server $port
