@echo off
setlocal EnableExtensions
chcp 65001 >nul
cd /d "%~dp0"
title Backup diario Flex Implantacao

echo ============================================================
echo  Configuracao do backup diario - 20h
echo ============================================================
echo.
echo O agendamento executara um backup consistente todos os dias as 20:00.
echo Os arquivos ficarao em: %CD%\backup\diario\V<VERSAO>\<DATA_HORA>
echo.
choice /C SN /N /M "Deseja criar ou atualizar esse agendamento? [S/N]: "
if errorlevel 2 exit /b 0

if not exist ".venv\Scripts\python.exe" (
 echo ERRO: ambiente virtual nao encontrado. Inicie o portal ao menos uma vez.
 pause
 exit /b 1
)
set "TASK_NAME=FlexImplantacao_Backup_Diario_20h"
set "COMMAND=powershell.exe -NoProfile -ExecutionPolicy Bypass -File \"%CD%\scripts\backup_diario.ps1\" -ProjectRoot \"%CD%\" -Reason \"agendado_20h\""
schtasks /Create /TN "%TASK_NAME%" /SC DAILY /ST 20:00 /TR "%COMMAND%" /F
if errorlevel 1 (
 echo.
 echo ERRO: nao foi possivel criar a tarefa. Tente executar como administrador.
 pause
 exit /b 1
)
echo.
echo Agendamento criado: %TASK_NAME%
echo Horario: todos os dias as 20:00
echo Log: %CD%\logs\backup-diario.log
echo.
choice /C SN /N /M "Deseja executar um backup de teste agora? [S/N]: "
if errorlevel 2 goto :fim
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%CD%\scripts\backup_diario.ps1" -ProjectRoot "%CD%" -Reason "teste_instalacao"
if errorlevel 1 (
 echo O teste falhou. Consulte logs\backup-diario.log.
 pause
 exit /b 2
)
:fim
echo Configuracao concluida.
pause
