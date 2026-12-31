# Rebuilds portable\python if it is lost or damaged. Needs internet, uv and the surge Conda environment on the laptop.
#   .\portable\setup.ps1                 Python, PyBullet and the pinned packages (large download)
#   .\portable\setup.ps1 -SkipPackages   Python and PyBullet only
param([string]$Destination = (Join-Path $PSScriptRoot 'python'), [switch]$SkipPackages)
$ErrorActionPreference = 'Stop'
$python = Join-Path $Destination 'python.exe'

function Copy-Folder([string]$From, [string]$To) {
    robocopy $From $To /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD __pycache__ | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "Copy failed ($LASTEXITCODE): $From" }
    $global:LASTEXITCODE = 0
}

if (-not (Test-Path $python)) {
    $found = uv python find --managed-python 3.11
    if ($LASTEXITCODE -ne 0) { throw 'No portable Python 3.11. Run: uv python install 3.11' }
    Copy-Folder (Split-Path $found -Parent) $Destination
}
$target = Join-Path $Destination 'Lib\site-packages'
if (-not (Test-Path (Join-Path $target 'pybullet_data'))) {
    # PyPI has no Windows PyBullet, so reuse the working build from the surge environment.
    $surge = Join-Path $env:USERPROFILE 'miniconda3\envs\surge'
    $packages = Join-Path $surge 'Lib\site-packages'
    if (-not (Test-Path (Join-Path $packages 'pybullet.cp311-win_amd64.pyd'))) { throw "PyBullet not found in $packages" }
    Copy-Item (Join-Path $packages 'pybullet.cp311-win_amd64.pyd') $target
    Copy-Item (Join-Path $surge 'msvcp140.dll'), (Join-Path $surge 'Library\bin\zlib.dll') $Destination
    foreach ($name in 'pybullet_data', 'pybullet_utils') { Copy-Folder (Join-Path $packages $name) (Join-Path $target $name) }
}
if (-not $SkipPackages) {
    uv pip install --python $python --break-system-packages --link-mode copy --torch-backend cu128 -r (Join-Path $PSScriptRoot 'requirements.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Package installation failed' }
}
Write-Host "Ready: $Destination"
