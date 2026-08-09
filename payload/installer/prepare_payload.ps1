$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$payload = Join-Path $PSScriptRoot "payload"
Remove-Item $payload -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $payload | Out-Null

$launcher = Join-Path $root "client\dist\CentroControleImplantacao.exe"
if (-not (Test-Path $launcher)) {
    & (Join-Path $root "client\build_launcher.ps1")
}
Copy-Item $launcher $payload -Force
Copy-Item (Join-Path $root "client\dist\client_config.json") $payload -Force
Copy-Item (Join-Path $root "app\static\icons\portal.ico") $payload -Force
Write-Host "Payload preparado em installer\payload" -ForegroundColor Green
