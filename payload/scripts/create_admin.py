import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from getpass import getpass

from sqlalchemy import select

from app.auth import hash_password, validate_password_strength
from app.database import SessionLocal
from app.models import User


def main() -> None:
    username = input("Usuario: ").strip().lower()
    full_name = input("Nome completo: ").strip()
    email = input("E-mail (opcional): ").strip()
    password = getpass("Senha: ")
    confirm = getpass("Confirme a senha: ")
    if password != confirm:
        raise SystemExit("As senhas nao conferem.")
    error = validate_password_strength(password)
    if error:
        raise SystemExit(error)

    with SessionLocal() as db:
        if db.scalar(select(User).where(User.username == username)):
            raise SystemExit("Ja existe um usuario com esse nome.")
        db.add(User(
            username=username,
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role="ADMIN",
            organization="Cavaguti",
            active=True,
            must_change_password=False,
        ))
        db.commit()
    print("Administrador criado com sucesso.")


if __name__ == "__main__":
    main()
