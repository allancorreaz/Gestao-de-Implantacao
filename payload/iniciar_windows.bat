@echo off
setlocal
cd /d "%~dp0"
set PIP_DISABLE_PIP_VERSION_CHECK=1

echo ================================================
echo  Centro de Controle da Implantacao Flex Smart
echo ================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo ERRO: Python nao foi encontrado no computador.
    echo Instale Python 3.11 ou superior e marque a opcao "Add Python to PATH".
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo [1/4] Criando ambiente virtual...
    python -m venv .venv
    if errorlevel 1 goto :erro
) else (
    echo [1/4] Ambiente virtual encontrado.
)

call .venv\Scripts\activate.bat

echo [2/4] Instalando/verificando dependencias...
python -m pip install -r requirements.txt
if errorlevel 1 goto :erro
python -m pip check
if errorlevel 1 goto :erro

echo [3/4] Preparando banco de dados...
python seed.py
if errorlevel 1 goto :erro

echo [4/4] Abrindo o portal...
start "" cmd /c "timeout /t 3 /nobreak >nul && start http://127.0.0.1:8000"
python run.py
goto :fim

:erro
echo.
echo Nao foi possivel iniciar o portal. Copie a mensagem acima e envie para analise.
pause
exit /b 1

:fim
endlocal
