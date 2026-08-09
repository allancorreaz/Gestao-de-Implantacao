from __future__ import annotations

import os
from pathlib import Path
from urllib.parse import quote_plus

from dotenv import load_dotenv
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
DEFAULT_SQLITE = f"sqlite:///{(BASE_DIR / 'data' / 'implantacao.db').as_posix()}"


def resolve_database_url():
    explicit = os.getenv("DATABASE_URL", "").strip()
    if explicit:
        return explicit

    server = os.getenv("DB_SERVER", "").strip()
    if server:
        return URL.create(
            "mssql+pyodbc",
            username=os.getenv("DB_USER", "flexportal"),
            password=os.getenv("DB_PASSWORD", ""),
            host=server,
            port=int(os.getenv("DB_PORT", "1433")) if os.getenv("DB_PORT") else None,
            database=os.getenv("DB_NAME", "FlexImplantacao"),
            query={
                "driver": os.getenv("DB_DRIVER", "ODBC Driver 18 for SQL Server"),
                "Encrypt": os.getenv("DB_ENCRYPT", "yes"),
                "TrustServerCertificate": os.getenv("DB_TRUST_SERVER_CERTIFICATE", "yes"),
                "APP": "FlexPortal",
            },
        )
    return DEFAULT_SQLITE


DATABASE_URL = resolve_database_url()
DATABASE_URL_TEXT = str(DATABASE_URL)

connect_args: dict = {}
engine_kwargs: dict = {
    "pool_pre_ping": True,
    "pool_recycle": int(os.getenv("DB_POOL_RECYCLE", "1800")),
    "future": True,
}

if DATABASE_URL_TEXT.startswith("sqlite"):
    connect_args = {"check_same_thread": False}
else:
    engine_kwargs.update(
        pool_size=int(os.getenv("DB_POOL_SIZE", "10")),
        max_overflow=int(os.getenv("DB_MAX_OVERFLOW", "20")),
        pool_timeout=int(os.getenv("DB_POOL_TIMEOUT", "30")),
    )

engine = create_engine(DATABASE_URL, connect_args=connect_args, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


if DATABASE_URL_TEXT.startswith("sqlite"):
    @event.listens_for(Engine, "connect")
    def _sqlite_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def database_backend() -> str:
    if DATABASE_URL_TEXT.startswith("mssql"):
        return "SQL Server"
    if DATABASE_URL_TEXT.startswith("postgresql"):
        return "PostgreSQL"
    return "SQLite"
