$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$client = $PSScriptRoot
$venv = Join-Path $client ".build-venv"
$python = Join-Path $venv "Scripts\python.exe"

if (-not (Test-Path $python)) {
    py -3 -m venv $venv
}
& $python -m pip install --upgrade pip
& $python -m pip install -r (Join-Path $client "requirements-build.txt")

$icon = Join-Path $root "app\static\icons\portal.ico"
& $python -m PyInstaller `
    --noconfirm `
    --clean `
    --onefile `
    --windowed `
    --name "CentroControleImplantacao" `
    --icon $icon `
    --distpath (Join-Path $client "dist") `
    --workpath (Join-Path $client "build") `
    --specpath $client `
    (Join-Path $client "launcher.py")

Copy-Item (Join-Path $client "client_config.example.json") (Join-Path $client "dist\client_config.json") -Force
Write-Host "Cliente gerado em client\dist" -ForegroundColor Green
