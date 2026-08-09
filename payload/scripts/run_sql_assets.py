from __future__ import annotations

import os
import re
from pathlib import Path

import pyodbc

ROOT = Path(__file__).resolve().parents[1]


def split_batches(script: str) -> list[str]:
    return [part.strip() for part in re.split(r"^\s*GO\s*(?:--.*)?$", script, flags=re.I | re.M) if part.strip()]


def strip_sqlcmd(script: str, database: str) -> str:
    lines = []
    for line in script.splitlines():
        if line.lstrip().startswith(":setvar"):
            continue
        lines.append(line.replace("$(DatabaseName)", database))
    return "\n".join(lines)


def connection():
    server = os.getenv("DB_SERVER", "sqlserver")
    port = os.getenv("DB_PORT", "1433")
    database = os.getenv("DB_NAME", "FlexImplantacao")
    user = os.getenv("DB_ADMIN_USER", "sa")
    password = os.environ["DB_ADMIN_PASSWORD"]
    driver = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    return pyodbc.connect(
        f"DRIVER={{{driver}}};SERVER={server},{port};DATABASE={database};UID={user};PWD={password};"
        "Encrypt=yes;TrustServerCertificate=yes;APP=FlexPortalSqlAssets;",
        autocommit=True,
    )


def main() -> None:
    database = os.getenv("DB_NAME", "FlexImplantacao")
    files = [ROOT / "sql" / "002_create_database_audit.sql", ROOT / "sql" / "003_management_views.sql"]
    with connection() as conn:
        cursor = conn.cursor()
        for path in files:
            text = strip_sqlcmd(path.read_text(encoding="utf-8"), database)
            for batch in split_batches(text):
                cursor.execute(batch)
            print(f"Aplicado: {path.name}")


if __name__ == "__main__":
    main()
