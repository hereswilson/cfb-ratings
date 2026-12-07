# Weekly update: download the season's FBS and FCS games from ESPN, then rate every team.
#   ./scripts/weekly.ps1            # current season
#   ./scripts/weekly.ps1 -Season 2025
param([int]$Season = $(if ((Get-Date).Month -le 2) { (Get-Date).Year - 1 } else { (Get-Date).Year }))

$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

uv run python -m cfbratings fetch --season $Season
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
uv run python -m cfbratings rate --season $Season
exit $LASTEXITCODE
