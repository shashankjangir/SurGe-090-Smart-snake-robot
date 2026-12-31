# .\Train.cmd in the project folder runs this and takes the same options.
# .\train.ps1                          new run, 5 million steps
# .\train.ps1 -Steps 100000000 -Name lab1
# .\train.ps1 -Resume                  continue the newest run (-Steps is the new total)
param([long]$Steps = 5000000, [string]$Name = '', [int]$Robots = 0, [ValidateSet('auto', 'gpu', 'cpu')][string]$Device = 'auto', [switch]$Resume)
$options = @('-m', 'training.train_policy', '--steps', "$Steps", '--robots', "$Robots", '--device', $Device)
if ($Name) { $options += @('--name', $Name) }
if ($Resume) { $options += '--resume' }
& (Join-Path $PSScriptRoot 'run.ps1') -Arguments $options
exit $LASTEXITCODE
