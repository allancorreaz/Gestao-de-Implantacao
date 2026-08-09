import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Em CI e testes locais, usa banco descartável se DATABASE_URL não estiver definido.
test_db = ROOT / "data" / "smoke_test.db"
if test_db.exists():
    test_db.unlink()
os.environ.setdefault("DATABASE_URL", f"sqlite:///{test_db.as_posix()}")
os.environ.setdefault("INITIAL_ADMIN_PASSWORD", "Admin@123!")

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from app.auth import hash_password  # noqa: E402
from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Project, Task, User  # noqa: E402


def csrf_from(html: str) -> str:
    match = re.search(r'name="_csrf"\s+value="([^"]+)"', html)
    if not match:
        raise AssertionError("CSRF não encontrado")
    return match.group(1)


def login(client: TestClient, username: str, password: str) -> None:
    response = client.post("/login", data={"username": username, "password": password}, follow_redirects=False)
    assert response.status_code == 303, response.text


def main() -> None:
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/login").status_code == 200
        login(client, "admin", "Admin@123!")
        assert client.get("/data").status_code == 200
        assert client.get("/admin/users").status_code == 200
        assert client.get("/data/tarefas/export.xlsx").status_code == 200
        client.post("/logout", data={"_csrf": csrf_from(client.get("/").text)})

    with SessionLocal() as db:
        project = db.scalar(select(Project).order_by(Project.id).limit(1))
        standard = User(username="operador", full_name="Operador Teste", password_hash=hash_password("Operador@123"), role="PADRAO", active=True, must_change_password=False)
        readonly = User(username="consulta", full_name="Consulta Teste", password_hash=hash_password("Consulta@123"), role="CONSULTA", active=True, must_change_password=False)
        db.add_all([standard, readonly])
        db.flush()
        task = Task(project_id=project.id, title="Tarefa de teste", status="ABERTA", priority="MEDIA", impact="MEDIO", created_by_id=1)
        db.add(task)
        db.commit()
        task_id = task.id

    with TestClient(app) as client:
        login(client, "operador", "Operador@123")
        page = client.get(f"/tasks/{task_id}")
        assert page.status_code == 200
        csrf = csrf_from(page.text)
        response = client.post(f"/tasks/{task_id}/claim", data={"_csrf": csrf}, follow_redirects=False)
        assert response.status_code == 303
        page = client.get(f"/tasks/{task_id}")
        csrf = csrf_from(page.text)
        response = client.post(
            f"/tasks/{task_id}/status",
            data={"status": "EM_ANDAMENTO", "comment": "Início do teste", "return_to": f"/tasks/{task_id}", "_csrf": csrf},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert client.get("/admin/users").status_code == 403

    with TestClient(app) as client:
        login(client, "consulta", "Consulta@123")
        page = client.get(f"/tasks/{task_id}")
        csrf = csrf_from(page.text)
        response = client.post(
            f"/tasks/{task_id}/status",
            data={"status": "CONCLUIDA", "comment": "Não permitido", "return_to": "/tasks", "_csrf": csrf},
        )
        assert response.status_code == 403
        assert client.get("/data/tarefas/export.csv").status_code == 200

    print("Smoke test concluído com sucesso: login, permissões, tarefas e exportações.")
    if test_db.exists():
        test_db.unlink()


if __name__ == "__main__":
    main()
