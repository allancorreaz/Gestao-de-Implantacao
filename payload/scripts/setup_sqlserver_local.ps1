$ErrorActionPreference = "Stop"

Write-Host "====================================================" -ForegroundColor Cyan
Write-Host " Configuracao do SQL Server - Portal de Implantacao" -ForegroundColor Cyan
Write-Host "====================================================" -ForegroundColor Cyan

$root = Split-Path -Parent $PSScriptRoot
$sqlDir = Join-Path $root "sql"

$server = Read-Host "Servidor/instancia do SQL Server (ex.: localhost, .\SQLEXPRESS ou DC)"
if ([string]::IsNullOrWhiteSpace($server)) { $server = "localhost" }

$dbName = Read-Host "Nome do banco [FlexImplantacao]"
if ([string]::IsNullOrWhiteSpace($dbName)) { $dbName = "FlexImplantacao" }

$appLogin = Read-Host "Login SQL da aplicacao [flexportal]"
if ([string]::IsNullOrWhiteSpace($appLogin)) { $appLogin = "flexportal" }

$secure = Read-Host "Senha forte para o login da aplicacao" -AsSecureString
$ptr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try { $appPassword = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($ptr) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($ptr) }

if ($appPassword.Length -lt 12) {
    throw "A senha precisa ter pelo menos 12 caracteres."
}

$sqlcmd = Get-Command sqlcmd -ErrorAction SilentlyContinue
if (-not $sqlcmd) {
    throw "O comando sqlcmd nao foi encontrado. Instale as ferramentas de linha de comando do SQL Server e execute novamente."
}

Write-Host "`n[1/5] Criando banco e login..." -ForegroundColor Yellow
& sqlcmd -S $server -E -b -i (Join-Path $sqlDir "001_create_database.sql") `
    -v DatabaseName="$dbName" AppLogin="$appLogin" AppPassword="$appPassword"

$encodedPassword = [System.Uri]::EscapeDataString($appPassword)
$encodedLogin = [System.Uri]::EscapeDataString($appLogin)
$encodedServer = $server.Replace("\", "%5C")
$databaseUrl = "mssql+pyodbc://${encodedLogin}:${encodedPassword}@${encodedServer}/${dbName}?driver=ODBC+Driver+18+for+SQL+Server&Encrypt=yes&TrustServerCertificate=yes&APP=FlexPortal"

$secretBytes = New-Object byte[] 48
[Security.Cryptography.RandomNumberGenerator]::Fill($secretBytes)
$secretKey = [Convert]::ToBase64String($secretBytes)

$envContent = @"
APP_NAME=Centro de Controle da Implantacao Flex Smart
APP_HOST=0.0.0.0
APP_PORT=8000
APP_RELOAD=false
SECRET_KEY=$secretKey
HTTPS_ONLY=false
DATABASE_URL=$databaseUrl
INITIAL_ADMIN_USERNAME=admin
INITIAL_ADMIN_PASSWORD=Admin@123!
INITIAL_ADMIN_FULL_NAME=Administrador do Portal
"@
Set-Content -Path (Join-Path $root ".env") -Value $envContent -Encoding UTF8

Write-Host "[2/5] Instalando dependencias e criando tabelas..." -ForegroundColor Yellow
$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    py -3 -m venv (Join-Path $root ".venv")
}
& $python -m pip install --upgrade pip
& $python -m pip install -r (Join-Path $root "requirements.txt")
& $python (Join-Path $root "seed.py")

Write-Host "[3/5] Criando auditoria de alteracoes feitas por SSMS..." -ForegroundColor Yellow
& sqlcmd -S $server -E -b -i (Join-Path $sqlDir "002_create_database_audit.sql") -v DatabaseName="$dbName"

Write-Host "[4/5] Criando views gerenciais para o SSMS..." -ForegroundColor Yellow
& sqlcmd -S $server -E -b -i (Join-Path $sqlDir "003_management_views.sql") -v DatabaseName="$dbName"

Write-Host "[5/5] Testando conexao da aplicacao..." -ForegroundColor Yellow
& $python (Join-Path $PSScriptRoot "test_connection.py")

Write-Host "`nConfiguracao concluida." -ForegroundColor Green
Write-Host "Banco: $dbName"
Write-Host "Servidor: $server"
Write-Host "Arquivo .env criado em: $root"
Write-Host "A senha nao foi exibida nem gravada nos scripts SQL. Ela esta apenas no .env local."
