# Tests this computer and finds how many robots to train at once.
& (Join-Path $PSScriptRoot 'run.ps1') -Arguments (Join-Path $PSScriptRoot 'lab_check.py')
exit $LASTEXITCODE
