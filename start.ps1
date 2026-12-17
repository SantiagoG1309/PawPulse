<#
.SYNOPSIS
  Starts PawPulse locally: creates .venv if needed, installs requirements, launches uvicorn.
.EXAMPLE
  .\start.ps1
  .\start.ps1 -Port 8000 -ResetDb
#>
param(
  [int]$Port = 8000,
  [switch]$ResetDb,
  [switch]$SkipInstall
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$venv = Join-Path $root ".venv"
$py = Join-Path $venv "Scripts\python.exe"
if (-not (Test-Path $py)) {
  Write-Host ">> Creating virtual environment in .venv ..."
  if (Get-Command py -ErrorAction SilentlyContinue) { py -3 -m venv .venv } else { python -m venv .venv }
}
if (-not $SkipInstall) {
  Write-Host ">> Installing requirements (quiet) ..."
  & $py -m pip install --quiet --disable-pip-version-check -r requirements.txt
}
if ($ResetDb) {
  Get-ChildItem (Join-Path $root "data") -Filter "pawpulse.db*" -ErrorAction SilentlyContinue | Remove-Item -Force
  Write-Host ">> Removed old data/pawpulse.db (it will be re-seeded on startup)."
}
Write-Host ">> Starting PawPulse at http://localhost:$Port  (Ctrl+C to stop)"
& $py -m uvicorn src.backend.main:app --host 127.0.0.1 --port $Port
