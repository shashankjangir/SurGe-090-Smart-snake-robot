# Opens the full dashboard. Close it with Ctrl+C.
param([int]$Port = 5000, [switch]$NoBrowser)
if (-not $NoBrowser) {
    Start-Job { param($url) Start-Sleep 5; Start-Process $url } -ArgumentList "http://127.0.0.1:$Port/gen3" | Out-Null
}
& (Join-Path $PSScriptRoot 'run.ps1') -Arguments @('backend\web_dashboard\web_app.py', '--port', "$Port")
exit $LASTEXITCODE
