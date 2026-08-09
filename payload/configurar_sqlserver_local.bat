@echo off
setlocal
cd /d "%~dp0"
echo ====================================================
echo  Trocar o banco local SQLite por SQL Server
echo ====================================================
echo.
echo Esta etapa e opcional. Use-a somente depois de validar o portal local.
echo O banco FlexImplantacao passara a aparecer no SSMS.
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup_sqlserver_local.ps1"
if errorlevel 1 (
    echo.
    echo A configuracao nao foi concluida.
    pause
    exit /b 1
)
echo.
echo Reinicie o servico ou o portal para usar o SQL Server.
pause
