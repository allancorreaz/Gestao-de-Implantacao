param(
    [string]$Server = "localhost",
    [string]$Database = "FlexImplantacao"
)
$root = Split-Path -Parent $PSScriptRoot
sqlcmd -S $Server -E -b -i (Join-Path $root "sql\004_rebuild_audit_after_schema_change.sql") -v DatabaseName="$Database"
Write-Host "Triggers de auditoria atualizados." -ForegroundColor Green
