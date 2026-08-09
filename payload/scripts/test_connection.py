import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from sqlalchemy import select, text

from app.database import SessionLocal, database_backend
from app.models import Project, User


def main() -> None:
    with SessionLocal() as db:
        db.execute(text("SELECT 1"))
        project = db.scalar(select(Project).order_by(Project.id).limit(1))
        users = len(db.scalars(select(User)).all())
        print("Conexao: OK")
        print(f"Banco: {database_backend()}")
        print(f"Projeto: {project.name if project else 'ainda nao criado'}")
        print(f"Usuarios: {users}")


if __name__ == "__main__":
    main()
