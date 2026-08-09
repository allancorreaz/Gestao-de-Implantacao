@echo off
setlocal EnableExtensions EnableDelayedExpansion
chcp 65001 >nul
title Atualizacao Flex Implantacao V7.2

echo ============================================================
echo  Atualizacao automatizada Flex Implantacao - para V7.2.0
echo ============================================================
echo.
set "DEFAULT_TARGET=C:\Projetos\FlexImplantacaoV3\flex_implantacao_portal_v4"
set "TARGET=%~1"
if not defined TARGET set /p "TARGET=Informe a pasta atual do portal [%DEFAULT_TARGET%]: "
if not defined TARGET set "TARGET=%DEFAULT_TARGET%"
for %%I in ("%TARGET%") do set "TARGET=%%~fI"

if not exist "%TARGET%\app\main.py" (
 echo ERRO: app\main.py nao foi localizado em:
 echo %TARGET%
 pause
 exit /b 1
)
if not exist "%TARGET%\VERSION" (
 echo ERRO: VERSION nao foi localizado nessa pasta.
 pause
 exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "$c=Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue; if($c){exit 9}else{exit 0}"
if errorlevel 9 (
 echo ERRO: o portal ainda esta ativo na porta 8000.
 echo Pare-o com CTRL+C antes da atualizacao.
 pause
 exit /b 9
)

set "CURRENT_VERSION="
set /p CURRENT_VERSION=<"%TARGET%\VERSION"
set "NEW_VERSION=7.2.0"
echo.
echo Instalacao localizada: %TARGET%
echo Versao atual: %CURRENT_VERSION%
echo Versao de destino: %NEW_VERSION%
echo.
echo O processo fara automaticamente:
echo  1. Backup da versao atual;
echo  2. Arquivamento deste pacote em updates\V%NEW_VERSION%;
echo  3. Aplicacao da nova versao sobre a instalacao atual;
echo  4. Validacao da sintaxe e da versao;
echo  5. Oferta de backup diario as 20h.
echo.
choice /C SN /N /M "Confirma o backup e a atualizacao? [S/N]: "
if errorlevel 2 exit /b 0

for /f %%T in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HH-mm-ss"') do set "STAMP=%%T"
set "BACKUP=%TARGET%\backup\atualizacoes\V%CURRENT_VERSION%\backup_%STAMP%"
set "ARCHIVE=%TARGET%\updates\V%NEW_VERSION%\%STAMP%"
mkdir "%BACKUP%" >nul 2>&1
mkdir "%ARCHIVE%" >nul 2>&1

 echo [1/7] Criando backup automatico da V%CURRENT_VERSION%...
for %%D in (app docs scripts sql service client mobile installer data) do (
 if exist "%TARGET%\%%D" robocopy "%TARGET%\%%D" "%BACKUP%\%%D" /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP >nul
)
for %%F in (.env .env.example .env.sqlserver.example .env.docker.example README.md CHANGELOG.md VERSION requirements.txt requirements-windows-service.txt iniciar_windows.bat instalar_servico_windows.bat configurar_sqlserver_local.bat docker-compose.yml Dockerfile run.py seed.py) do (
 if exist "%TARGET%\%%F" copy /Y "%TARGET%\%%F" "%BACKUP%\%%F" >nul
)
if not exist "%BACKUP%\VERSION" (
 echo ERRO: o backup nao foi criado corretamente.
 pause
 exit /b 2
)

 echo [2/7] Arquivando o pacote da V%NEW_VERSION%...
robocopy "%~dp0" "%ARCHIVE%" /E /R:1 /W:1 /XD "%ARCHIVE%" /NFL /NDL /NJH /NJS /NP >nul

 echo [3/7] Removendo caches antigos...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-ChildItem -LiteralPath '%TARGET%' -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue; Remove-Item -LiteralPath '%TARGET%\.pytest_cache' -Recurse -Force -ErrorAction SilentlyContinue"

 echo [4/7] Aplicando a V%NEW_VERSION% sobre a instalacao atual...
robocopy "%~dp0payload" "%TARGET%" /E /R:1 /W:1 /XF .env implantacao.db /XD backup updates .venv /NFL /NDL /NJH /NJS /NP >nul
if errorlevel 8 (
 echo ERRO: falha ao copiar arquivos.
 echo Backup preservado em: %BACKUP%
 pause
 exit /b 3
)
if not exist "%TARGET%\data" mkdir "%TARGET%\data"
if not exist "%TARGET%\data\attachments" mkdir "%TARGET%\data\attachments"
if not exist "%TARGET%\logs" mkdir "%TARGET%\logs"

 echo [5/7] Validando sintaxe...
if exist "%TARGET%\.venv\Scripts\python.exe" (
 "%TARGET%\.venv\Scripts\python.exe" -c "import compileall,sys; sys.exit(0 if compileall.compile_dir(r'%TARGET%\app',quiet=1) and compileall.compile_dir(r'%TARGET%\scripts',quiet=1) else 1)"
 if errorlevel 1 (
  echo ERRO: a validacao de sintaxe falhou.
  echo Nao inicie o portal. Backup: %BACKUP%
  pause
  exit /b 4
 )
)

 echo [6/7] Confirmando a versao instalada...
set "INSTALLED_VERSION="
set /p INSTALLED_VERSION=<"%TARGET%\VERSION"
if not "%INSTALLED_VERSION%"=="%NEW_VERSION%" (
 echo ERRO: VERSION retornou %INSTALLED_VERSION% em vez de %NEW_VERSION%.
 echo Backup: %BACKUP%
 pause
 exit /b 5
)

 echo [7/7] Configurando protecao de backup...
echo.
choice /C SN /N /M "Deseja instalar agora o backup diario automatico as 20h? [S/N]: "
if errorlevel 2 goto :concluido
call "%TARGET%\instalar_backup_diario.bat"

:concluido
echo.
echo ============================================================
echo  Atualizacao concluida com sucesso para V%NEW_VERSION%
echo ============================================================
echo Backup da versao anterior:
echo %BACKUP%
echo.
echo Pacote arquivado em:
echo %ARCHIVE%
echo.
echo Seus dados, usuarios, tickets, configuracoes e anexos foram preservados.
echo Agora execute iniciar_windows.bat para testar a nova versao.
echo.
pause
exit /b 0
