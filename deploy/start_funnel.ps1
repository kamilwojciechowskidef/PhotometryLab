# No authentication. Default: validate/print the plan, without publishing anything.
param([switch]$Activate)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$pythonPath = Join-Path (Get-Location) '.venv/Scripts/python.exe'
$arguments = @('deploy/start_funnel.py')
if ($Activate) { $arguments += '--activate' }
& $pythonPath @arguments
exit $LASTEXITCODE
