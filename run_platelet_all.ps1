$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
python (Join-Path $PSScriptRoot "run_platelet_all.py") @args
exit $LASTEXITCODE
