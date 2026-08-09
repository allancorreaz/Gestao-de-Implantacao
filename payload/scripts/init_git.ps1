$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (-not (Test-Path ".git")) { git init }
git add .
git status
Write-Host "Revise o status. Depois execute: git commit -m 'Portal de implantacao v3'" -ForegroundColor Yellow
