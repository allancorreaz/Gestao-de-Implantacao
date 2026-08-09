param(
    [string]$ProjectRoot = (Split-Path -Parent $PSScriptRoot),
    [string]$Reason = "agendado"
)
$ErrorActionPreference = "Stop"
$logDir = Join-Path $ProjectRoot "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logFile = Join-Path $logDir "backup-diario.log"
$python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    throw "Python do ambiente virtual não encontrado: $python"
}
$stamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
"[$stamp] Início do backup ($Reason)" | Out-File -FilePath $logFile -Append -Encoding utf8
& $python (Join-Path $ProjectRoot "scripts\backup_application.py") --project-root $ProjectRoot --reason $Reason 2>&1 |
    Tee-Object -FilePath $logFile -Append
if ($LASTEXITCODE -ne 0) {
    throw "Backup falhou. Consulte $logFile"
}
"[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Backup concluído" | Out-File -FilePath $logFile -Append -Encoding utf8
