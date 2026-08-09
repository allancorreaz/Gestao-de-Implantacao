from __future__ import annotations

import json
import sys
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, simpledialog

APP_TITLE = "Centro de Controle da Implantação"
CONFIG_NAME = "client_config.json"
DEFAULT_URL = "http://localhost:8000"


def app_directory() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def config_path() -> Path:
    return app_directory() / CONFIG_NAME


def normalize_url(value: str) -> str:
    value = value.strip().rstrip("/")
    if value and not value.startswith(("http://", "https://")):
        value = "http://" + value
    return value


def load_config() -> dict:
    path = config_path()
    if not path.exists():
        return {"server_url": DEFAULT_URL}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"server_url": DEFAULT_URL}


def save_config(config: dict) -> None:
    config_path().write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def health_ok(server_url: str) -> tuple[bool, str]:
    try:
        with urllib.request.urlopen(server_url + "/health", timeout=5) as response:
            return response.status == 200, ""
    except urllib.error.URLError as exc:
        return False, str(exc.reason)
    except Exception as exc:  # noqa: BLE001
        return False, str(exc)


def ask_server_url(current: str) -> str | None:
    root = tk.Tk()
    root.withdraw()
    value = simpledialog.askstring(
        APP_TITLE,
        "Informe o endereço do servidor do portal.\n\n"
        "Exemplos:\n"
        "http://192.168.0.50:8000\n"
        "https://implantacao.cavaguti.local",
        initialvalue=current,
        parent=root,
    )
    root.destroy()
    return normalize_url(value) if value else None


def main() -> None:
    config = load_config()
    server_url = normalize_url(config.get("server_url", DEFAULT_URL))
    ok, error = health_ok(server_url)

    if not ok:
        root = tk.Tk()
        root.withdraw()
        change = messagebox.askyesno(
            APP_TITLE,
            f"Não foi possível acessar o servidor:\n{server_url}\n\n"
            f"Detalhe: {error}\n\nDeseja informar outro endereço?",
            parent=root,
        )
        root.destroy()
        if not change:
            raise SystemExit(1)
        new_url = ask_server_url(server_url)
        if not new_url:
            raise SystemExit(1)
        ok, error = health_ok(new_url)
        if not ok:
            root = tk.Tk()
            root.withdraw()
            messagebox.showerror(APP_TITLE, f"O novo endereço também não respondeu:\n{new_url}\n\n{error}", parent=root)
            root.destroy()
            raise SystemExit(1)
        server_url = new_url
        config["server_url"] = server_url
        save_config(config)

    webbrowser.open(server_url + "/login", new=2)


if __name__ == "__main__":
    main()
