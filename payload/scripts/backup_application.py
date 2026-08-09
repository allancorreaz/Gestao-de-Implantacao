from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlparse


def load_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def sqlite_path_from_url(database_url: str, project_root: Path) -> Path:
    prefix = "sqlite:///"
    raw = database_url[len(prefix):]
    path = Path(unquote(raw))
    if not path.is_absolute():
        path = project_root / path
    return path.resolve()


def backup_sqlite(source: Path, destination: Path) -> None:
    if not source.exists():
        raise FileNotFoundError(f"Banco SQLite não encontrado: {source}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(str(source))
    dst = sqlite3.connect(str(destination))
    try:
        with dst:
            src.backup(dst)
        check = dst.execute("PRAGMA integrity_check").fetchone()
        if not check or check[0] != "ok":
            raise RuntimeError(f"PRAGMA integrity_check retornou: {check}")
    finally:
        dst.close()
        src.close()


def backup_sqlserver(env: dict[str, str], destination: Path) -> Path:
    server = env.get("BACKUP_SQLSERVER_NAME", "localhost")
    database = env.get("BACKUP_SQLSERVER_DATABASE", "FlexImplantacao")
    use_windows = env.get("BACKUP_SQLSERVER_USE_WINDOWS_AUTH", "true").lower() in {"1", "true", "yes", "sim"}
    user = env.get("BACKUP_SQLSERVER_USER", "")
    password = env.get("BACKUP_SQLSERVER_PASSWORD", "")
    destination.parent.mkdir(parents=True, exist_ok=True)
    bak = destination.with_suffix(".bak")
    escaped = str(bak).replace("'", "''")
    query = (
        f"BACKUP DATABASE [{database}] TO DISK = N'{escaped}' "
        "WITH INIT, COMPRESSION, CHECKSUM, STATS = 10; "
        f"RESTORE VERIFYONLY FROM DISK = N'{escaped}' WITH CHECKSUM;"
    )
    command = ["sqlcmd", "-S", server, "-b", "-Q", query]
    if use_windows:
        command.insert(3, "-E")
    else:
        if not user or not password:
            raise RuntimeError("Usuário/senha do SQL Server não configurados para o backup.")
        command[3:3] = ["-U", user, "-P", password]
    subprocess.run(command, check=True)
    return bak


def copy_optional(source: Path, destination: Path) -> None:
    if not source.exists():
        return
    if source.is_dir():
        shutil.copytree(source, destination, dirs_exist_ok=True)
    else:
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)


def enforce_retention(version_dir: Path, retention_days: int) -> int:
    if retention_days <= 0 or not version_dir.exists():
        return 0
    cutoff = datetime.now().timestamp() - retention_days * 86400
    removed = 0
    for item in version_dir.iterdir():
        try:
            if item.is_dir() and item.stat().st_mtime < cutoff:
                shutil.rmtree(item)
                removed += 1
        except OSError:
            continue
    return removed


def main() -> int:
    parser = argparse.ArgumentParser(description="Backup consistente do Portal Flex Implantação")
    parser.add_argument("--project-root", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--reason", default="manual")
    args = parser.parse_args()

    root = Path(args.project_root).resolve()
    env = load_env(root / ".env")
    version = (root / "VERSION").read_text(encoding="utf-8").strip() if (root / "VERSION").exists() else "desconhecida"
    backup_root = Path(env.get("BACKUP_ROOT", str(root / "backup"))).expanduser()
    if not backup_root.is_absolute():
        backup_root = (root / backup_root).resolve()
    retention = int(env.get("BACKUP_RETENTION_DAYS", "30"))
    stamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    destination = backup_root / "diario" / f"V{version}" / stamp
    destination.mkdir(parents=True, exist_ok=False)

    database_url = env.get("DATABASE_URL", "sqlite:///./data/implantacao.db")
    manifest: dict[str, object] = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "reason": args.reason,
        "application_version": version,
        "project_root": str(root),
        "database_engine": "unknown",
        "files": [],
    }

    if database_url.startswith("sqlite:///"):
        source_db = sqlite_path_from_url(database_url, root)
        db_destination = destination / "data" / "implantacao.db"
        backup_sqlite(source_db, db_destination)
        manifest["database_engine"] = "sqlite"
        manifest["files"].append(str(db_destination.relative_to(destination)))
    elif database_url.startswith("mssql+"):
        bak = backup_sqlserver(env, destination / "database" / "FlexImplantacao")
        manifest["database_engine"] = "sqlserver"
        manifest["files"].append(str(bak.relative_to(destination)))
    else:
        raise RuntimeError(f"DATABASE_URL não suportada pelo backup automático: {database_url}")

    for relative in ["data/attachments", ".env", "VERSION", "README.md", "docs", "sql"]:
        source = root / relative
        target = destination / relative
        copy_optional(source, target)
        if source.exists():
            manifest["files"].append(relative)

    (destination / "backup_manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    removed = enforce_retention(backup_root / "diario" / f"V{version}", retention)
    print(f"BACKUP_OK={destination}")
    print(f"RETENTION_REMOVED={removed}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"BACKUP_ERROR={exc}", file=sys.stderr)
        raise SystemExit(1)
