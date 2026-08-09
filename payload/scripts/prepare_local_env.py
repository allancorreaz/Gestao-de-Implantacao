from __future__ import annotations

import secrets
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env"
if not ENV.exists():
    ENV.write_text(
        "\n".join(
            [
                "APP_NAME=Centro de Controle da Implantacao Flex Smart",
                "APP_HOST=127.0.0.1",
                "APP_PORT=8000",
                "APP_RELOAD=false",
                f"SECRET_KEY={secrets.token_urlsafe(48)}",
                "HTTPS_ONLY=false",
                "# Sem DATABASE_URL, o teste local usa data/implantacao.db (SQLite).",
                "INITIAL_ADMIN_USERNAME=admin",
                "INITIAL_ADMIN_PASSWORD=Admin@123!",
                "INITIAL_ADMIN_FULL_NAME=Administrador Principal",
                "",
            ]
        ),
        encoding="utf-8",
    )
    print(f"Arquivo criado: {ENV}")
else:
    print(f"Arquivo existente preservado: {ENV}")
