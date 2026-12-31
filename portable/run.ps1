# Shared launcher. Python, packages and caches stay on this drive; results go into the project.
param([Parameter(Mandatory)][string[]]$Arguments)
$python = Join-Path $PSScriptRoot 'python\python.exe'
if (-not (Test-Path $python)) { throw 'The python folder is missing. Run portable\setup.ps1 on the laptop first.' }
$cache = Join-Path $PSScriptRoot 'cache'
New-Item -ItemType Directory -Force $cache | Out-Null
$env:PYTHONNOUSERSITE = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONHOME = $null
$env:PYTHONPATH = $null
$env:WARP_CACHE_PATH = Join-Path $cache 'warp'
$env:TORCH_HOME = Join-Path $cache 'torch'
$env:MPLCONFIGDIR = $cache
Push-Location (Join-Path (Split-Path $PSScriptRoot -Parent) 'generations\gen3-experimental-3d')
try { & $python -W ignore @Arguments } finally { Pop-Location }
exit $LASTEXITCODE
