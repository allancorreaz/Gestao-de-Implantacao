from __future__ import annotations

import os
import re
import time

import pyodbc


def quote_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise ValueError(f"Identificador inválido: {value}")
    return f"[{value}]"


def connect(database: str, user: str, password: str, autocommit: bool = True):
    server = os.getenv("DB_SERVER", "sqlserver")
    port = os.getenv("DB_PORT", "1433")
    driver = os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server")
    encrypt = os.getenv("DB_ENCRYPT", "yes")
    trust = os.getenv("DB_TRUST_SERVER_CERTIFICATE", "yes")
    conn_str = (
        f"DRIVER={{{driver}}};SERVER={server},{port};DATABASE={database};"
        f"UID={user};PWD={password};Encrypt={encrypt};TrustServerCertificate={trust};"
        "APP=FlexPortalBootstrap;"
    )
    return pyodbc.connect(conn_str, autocommit=autocommit, timeout=10)


def main() -> None:
    db_name = os.getenv("DB_NAME", "FlexImplantacao")
    app_user = os.getenv("DB_USER", "flexportal")
    app_password = os.environ["DB_PASSWORD"]
    admin_user = os.getenv("DB_ADMIN_USER", "sa")
    admin_password = os.environ["DB_ADMIN_PASSWORD"]

    last_error = None
    for attempt in range(1, 61):
        try:
            with connect("master", admin_user, admin_password) as conn:
                cursor = conn.cursor()
                dbq = quote_identifier(db_name)
                userq = quote_identifier(app_user)
                cursor.execute(f"IF DB_ID(?) IS NULL EXEC('CREATE DATABASE {dbq}')", db_name)
                cursor.execute("SELECT 1 FROM sys.sql_logins WHERE name = ?", app_user)
                if cursor.fetchone() is None:
                    escaped_password = app_password.replace("'", "''")
                    cursor.execute(
                        f"CREATE LOGIN {userq} WITH PASSWORD=N'{escaped_password}', "
                        "CHECK_POLICY=ON, CHECK_EXPIRATION=OFF"
                    )

            with connect(db_name, admin_user, admin_password) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1 FROM sys.database_principals WHERE name = ?", app_user)
                if cursor.fetchone() is None:
                    cursor.execute(f"CREATE USER {userq} FOR LOGIN {userq}")
                for role in ("db_datareader", "db_datawriter", "db_ddladmin"):
                    cursor.execute(
                        "IF NOT EXISTS (SELECT 1 FROM sys.database_role_members rm "
                        "JOIN sys.database_principals r ON r.principal_id=rm.role_principal_id "
                        "JOIN sys.database_principals m ON m.principal_id=rm.member_principal_id "
                        "WHERE r.name=? AND m.name=?) "
                        f"ALTER ROLE [{role}] ADD MEMBER {userq}",
                        role,
                        app_user,
                    )
            print("SQL Server preparado com sucesso.")
            return
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            print(f"Aguardando SQL Server ({attempt}/60): {exc}")
            time.sleep(3)
    raise SystemExit(f"Não foi possível preparar o SQL Server: {last_error}")


if __name__ == "__main__":
    main()
