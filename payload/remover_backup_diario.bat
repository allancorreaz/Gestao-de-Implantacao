@echo off
setlocal
chcp 65001 >nul
set "TASK_NAME=FlexImplantacao_Backup_Diario_20h"
choice /C SN /N /M "Remover o agendamento diario de backup? [S/N]: "
if errorlevel 2 exit /b 0
schtasks /Delete /TN "%TASK_NAME%" /F
if errorlevel 1 (
 echo A tarefa nao foi encontrada ou nao pode ser removida.
) else (
 echo Agendamento removido. Os backups existentes foram preservados.
)
pause
