from pathlib import Path

from sqlalchemy import select

from app.database import Base, engine, SessionLocal
from app.models import ImplementationStage, Project
from app.migrations import apply_lightweight_migrations
from app.seed_data import seed_database
from app.services import import_methodology

Base.metadata.create_all(bind=engine)
apply_lightweight_migrations(engine)
with SessionLocal() as db:
    seed_database(db)
    project = db.scalar(select(Project).limit(1))
    has_stages = db.scalar(select(ImplementationStage.id).limit(1))
    model_path = Path(__file__).resolve().parent / "data" / "MODELO_IMPLANTACAO.xlsx"
    if project and not has_stages and model_path.exists():
        import_methodology(db, project.id, model_path.read_bytes(), model_path.name)
print("Banco preparado com sucesso.")
