@echo off
setlocal
cd /d "%~dp0"
fltmc >nul 2>&1
if errorlevel 1 (
    echo Execute como Administrador.
    pause
    exit /b 1
)
.venv\Scripts\python.exe service\windows_service.py stop >nul 2>&1
.venv\Scripts\python.exe service\windows_service.py remove
pause
