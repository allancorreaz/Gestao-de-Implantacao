import os
from pathlib import Path

from dotenv import load_dotenv
import uvicorn

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

if __name__ == "__main__":
    reload_enabled = os.getenv("APP_RELOAD", "false").lower() == "true"
    uvicorn.run(
        "app.main:app",
        host=os.getenv("APP_HOST", "127.0.0.1"),
        port=int(os.getenv("APP_PORT", "8000")),
        reload=reload_enabled,
        reload_excludes=[".venv/*", "data/*"] if reload_enabled else None,
        proxy_headers=True,
    )
