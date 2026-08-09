from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import servicemanager
import win32event
import win32service
import win32serviceutil

ROOT = Path(__file__).resolve().parent.parent
LOG_DIR = ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)


class FlexPortalService(win32serviceutil.ServiceFramework):
    _svc_name_ = "FlexImplantacaoPortal"
    _svc_display_name_ = "Flex Implantação - Portal"
    _svc_description_ = (
        "Hospeda o Centro de Controle da Implantação Flex Smart e inicia "
        "automaticamente com o Windows."
    )

    def __init__(self, args):
        super().__init__(args)
        self.stop_event = win32event.CreateEvent(None, 0, 0, None)
        self.process: subprocess.Popen | None = None

    def SvcStop(self):
        self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING)
        win32event.SetEvent(self.stop_event)
        self._stop_process()

    def SvcDoRun(self):
        servicemanager.LogInfoMsg(f"{self._svc_name_}: iniciando")
        self._run_server()

    def _run_server(self):
        python_exe = ROOT / ".venv" / "Scripts" / "python.exe"
        if not python_exe.exists():
            raise RuntimeError(f"Ambiente virtual não encontrado: {python_exe}")

        stdout_path = LOG_DIR / "service-output.log"
        with stdout_path.open("a", encoding="utf-8") as output:
            output.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] Serviço iniciado\n")
            output.flush()
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            while True:
                self.process = subprocess.Popen(
                    [str(python_exe), str(ROOT / "run.py")],
                    cwd=str(ROOT),
                    stdout=output,
                    stderr=subprocess.STDOUT,
                    stdin=subprocess.DEVNULL,
                    creationflags=creation_flags,
                    env={**os.environ, "PYTHONUNBUFFERED": "1"},
                )
                while True:
                    result = win32event.WaitForSingleObject(self.stop_event, 1000)
                    if result == win32event.WAIT_OBJECT_0:
                        self._stop_process()
                        return
                    if self.process.poll() is not None:
                        code = self.process.returncode
                        output.write(
                            f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] "
                            f"Servidor finalizado ({code}); nova tentativa em 5 segundos.\n"
                        )
                        output.flush()
                        servicemanager.LogErrorMsg(
                            f"{self._svc_name_}: servidor finalizado ({code}); reiniciando"
                        )
                        self.process = None
                        break
                if win32event.WaitForSingleObject(self.stop_event, 5000) == win32event.WAIT_OBJECT_0:
                    return

    def _stop_process(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        self.process = None


if __name__ == "__main__":
    win32serviceutil.HandleCommandLine(FlexPortalService)
