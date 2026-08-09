param(
    [string]$ProjectFile = ".\CentroControleImplantacao.ifp",
    [string]$Output = ".\output\CentroControleImplantacao-Setup.exe"
)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
& (Join-Path $PSScriptRoot "prepare_payload.ps1")

$builder = "C:\Program Files (x86)\solicus\InstallForge\bin\ifbuildx86.exe"
if (-not (Test-Path $builder)) {
    throw "InstallForge CLI não encontrado em: $builder"
}
$ifp = Join-Path $PSScriptRoot $ProjectFile
if (-not (Test-Path $ifp)) {
    throw "Crie e salve primeiro o projeto InstallForge em: $ifp. Siga README_INSTALLFORGE.md."
}
$outputPath = Join-Path $PSScriptRoot $Output
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $outputPath) | Out-Null
& $builder -i $ifp -o $outputPath --no-color
if ($LASTEXITCODE -ne 0) { throw "Falha no build do InstallForge." }
Write-Host "Instalador gerado: $outputPath" -ForegroundColor Green
