param(
    [Parameter(Mandatory=$true)][string]$ServerUrl
)
$ErrorActionPreference = "Stop"
$mobile = $PSScriptRoot
if (-not (Get-Command node -ErrorAction SilentlyContinue)) { throw "Node.js não encontrado." }
if (-not $ServerUrl.StartsWith("https://")) {
    throw "Para o APK, use um endereço HTTPS publicado. Exemplo: https://implantacao.cavaguti.com.br"
}
$uri = [Uri]$ServerUrl
$template = Get-Content (Join-Path $mobile "capacitor.config.template.json") -Raw
$config = $template.Replace("__SERVER_URL__", $ServerUrl.TrimEnd('/')).Replace("__SERVER_HOST__", $uri.Host)
Set-Content (Join-Path $mobile "capacitor.config.json") $config -Encoding UTF8
Push-Location $mobile
try {
    npm install
    if (-not (Test-Path (Join-Path $mobile "android"))) { npx cap add android }
    npx cap sync android
    Push-Location (Join-Path $mobile "android")
    try { .\gradlew.bat assembleDebug }
    finally { Pop-Location }
    Write-Host "APK gerado em mobile\android\app\build\outputs\apk\debug\app-debug.apk" -ForegroundColor Green
} finally { Pop-Location }
