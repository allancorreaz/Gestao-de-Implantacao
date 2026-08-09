@echo off
setlocal
cd /d "%~dp0"
fltmc >nul 2>&1
if errorlevel 1 (
    echo ERRO: execute este arquivo como Administrador.
    echo Clique com o botao direito e escolha "Executar como administrador".
    pause
    exit /b 1
)

echo ====================================================
echo  Instalacao do Portal como Servico do Windows
echo ====================================================
where python >nul 2>nul
if errorlevel 1 (
    echo Python nao encontrado. Instale Python 3.11 ou superior.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
if errorlevel 1 goto :erro
.venv\Scripts\python.exe -m pip install -r requirements-windows-service.txt
if errorlevel 1 goto :erro
.venv\Scripts\python.exe scripts\prepare_local_env.py
.venv\Scripts\python.exe seed.py
if errorlevel 1 goto :erro

sc query FlexImplantacaoPortal >nul 2>&1
if not errorlevel 1 (
    echo Servico existente encontrado. Atualizando...
    .venv\Scripts\python.exe service\windows_service.py stop >nul 2>&1
    .venv\Scripts\python.exe service\windows_service.py remove >nul 2>&1
    timeout /t 2 /nobreak >nul
)

.venv\Scripts\python.exe service\windows_service.py --startup auto install
if errorlevel 1 goto :erro
.venv\Scripts\python.exe service\windows_service.py start
if errorlevel 1 goto :erro

timeout /t 4 /nobreak >nul
start "" http://127.0.0.1:8000
echo.
echo Servico instalado e iniciado com sucesso.
echo O CMD pode ser fechado. O portal continuara ativo e iniciara com o Windows.
echo Logs: %~dp0logs\service-output.log
pause
exit /b 0

:erro
echo.
echo Falha ao instalar o servico. Verifique a mensagem acima.
pause
exit /b 1
