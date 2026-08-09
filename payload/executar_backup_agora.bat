@echo off
setlocal
chcp 65001 >nul
cd /d "%~dp0"
echo Executando backup manual consistente...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%CD%\scripts\backup_diario.ps1" -ProjectRoot "%CD%" -Reason "manual"
if errorlevel 1 (
 echo.
 echo Falha no backup. Consulte logs\backup-diario.log.
 pause
 exit /b 1
)
echo.
echo Backup concluido com sucesso.
pause
