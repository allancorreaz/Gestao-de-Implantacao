param(
    [string]$Server = "localhost",
    [string]$Database = "FlexImplantacao",
    [string]$BackupDirectory = "C:\SQLBackups"
)
$ErrorActionPreference = "Stop"
New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
$file = Join-Path $BackupDirectory "${Database}_${stamp}.bak"
$query = "BACKUP DATABASE [$Database] TO DISK = N'$file' WITH INIT, COMPRESSION, CHECKSUM, STATS = 10; RESTORE VERIFYONLY FROM DISK = N'$file' WITH CHECKSUM;"
sqlcmd -S $Server -E -b -Q $query
Write-Host "Backup validado: $file" -ForegroundColor Green
