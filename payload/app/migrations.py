from __future__ import annotations

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine


def _has_column(engine: Engine, table: str, column: str) -> bool:
    inspector = inspect(engine)
    return any(item["name"].lower() == column.lower() for item in inspector.get_columns(table))


def _execute(engine: Engine, sql: str) -> None:
    with engine.begin() as connection:
        connection.execute(text(sql))


def apply_lightweight_migrations(engine: Engine) -> None:
    """Aplica pequenas migrações idempotentes sem apagar dados existentes.

    O projeto usa create_all para novas instalações. Esta função cobre bancos
    já existentes em SQLite e SQL Server durante atualizações do portal.
    """

    dialect = engine.dialect.name
    if dialect not in {"sqlite", "mssql"}:
        return

    if not _has_column(engine, "users", "is_super_admin"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE users ADD COLUMN is_super_admin BOOLEAN NOT NULL DEFAULT 0")
        else:
            _execute(engine, "ALTER TABLE users ADD is_super_admin BIT NOT NULL CONSTRAINT DF_users_is_super_admin DEFAULT 0")

    if not _has_column(engine, "users", "last_logout_at"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE users ADD COLUMN last_logout_at DATETIME NULL")
        else:
            _execute(engine, "ALTER TABLE users ADD last_logout_at DATETIME2 NULL")

    if not _has_column(engine, "tickets", "justification"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE tickets ADD COLUMN justification TEXT NOT NULL DEFAULT ''")
        else:
            _execute(engine, "ALTER TABLE tickets ADD justification NVARCHAR(MAX) NOT NULL CONSTRAINT DF_tickets_justification DEFAULT N''")

    if not _has_column(engine, "tickets", "actions_snapshot"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE tickets ADD COLUMN actions_snapshot TEXT NOT NULL DEFAULT ''")
        else:
            _execute(engine, "ALTER TABLE tickets ADD actions_snapshot NVARCHAR(MAX) NOT NULL CONSTRAINT DF_tickets_actions_snapshot DEFAULT N''")

    if not _has_column(engine, "tickets", "actions_snapshot_hash"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE tickets ADD COLUMN actions_snapshot_hash VARCHAR(64) NOT NULL DEFAULT ''")
        else:
            _execute(engine, "ALTER TABLE tickets ADD actions_snapshot_hash VARCHAR(64) NOT NULL CONSTRAINT DF_tickets_actions_snapshot_hash DEFAULT ''")

    if not _has_column(engine, "ticket_movements", "source_hash"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE ticket_movements ADD COLUMN source_hash VARCHAR(64) NULL")
        else:
            _execute(engine, "ALTER TABLE ticket_movements ADD source_hash VARCHAR(64) NULL")

    if not _has_column(engine, "ticket_movements", "source_origin"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE ticket_movements ADD COLUMN source_origin VARCHAR(40) NOT NULL DEFAULT 'MANUAL'")
        else:
            _execute(engine, "ALTER TABLE ticket_movements ADD source_origin VARCHAR(40) NOT NULL CONSTRAINT DF_ticket_movements_source_origin DEFAULT 'MANUAL'")

    if not _has_column(engine, "tickets", "actions_parser_version"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE tickets ADD COLUMN actions_parser_version INTEGER NOT NULL DEFAULT 0")
        else:
            _execute(engine, "ALTER TABLE tickets ADD actions_parser_version INT NOT NULL CONSTRAINT DF_tickets_actions_parser_version DEFAULT 0")

    if not _has_column(engine, "ticket_movements", "external_action_number"):
        if dialect == "sqlite":
            _execute(engine, "ALTER TABLE ticket_movements ADD COLUMN external_action_number VARCHAR(30) NOT NULL DEFAULT ''")
        else:
            _execute(engine, "ALTER TABLE ticket_movements ADD external_action_number VARCHAR(30) NOT NULL CONSTRAINT DF_ticket_movements_external_action_number DEFAULT ''")

    # O primeiro ADMIN existente torna-se o administrador principal. Isso é
    # executado apenas quando ainda não existe nenhum superadministrador.
    if dialect == "sqlite":
        _execute(
            engine,
            """
            UPDATE users
               SET is_super_admin = 1
             WHERE id = (
                 SELECT id FROM users
                  WHERE role = 'ADMIN'
                  ORDER BY id
                  LIMIT 1
             )
               AND NOT EXISTS (SELECT 1 FROM users WHERE is_super_admin = 1)
            """,
        )
    else:
        _execute(
            engine,
            """
            IF NOT EXISTS (SELECT 1 FROM users WHERE is_super_admin = 1)
            BEGIN
                UPDATE users
                   SET is_super_admin = 1
                 WHERE id = (SELECT TOP 1 id FROM users WHERE role = 'ADMIN' ORDER BY id)
            END
            """,
        )
