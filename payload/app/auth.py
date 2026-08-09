from __future__ import annotations

import hashlib
import hmac
import secrets
from typing import Optional

from fastapi import HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import User
from .audit_auto import set_audit_context

PBKDF2_ITERATIONS = 310_000
ROLE_ADMIN = "ADMIN"
ROLE_STANDARD = "PADRAO"
ROLE_READONLY = "CONSULTA"
ROLE_BOARD = "DIRETORIA"
VALID_ROLES = {ROLE_ADMIN, ROLE_STANDARD, ROLE_READONLY, ROLE_BOARD}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_hex, digest_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt_hex), int(iterations)
        )
        return hmac.compare_digest(candidate.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def validate_password_strength(password: str) -> None:
    if len(password) < 10:
        raise ValueError("A senha deve possuir pelo menos 10 caracteres.")
    if not any(c.isupper() for c in password):
        raise ValueError("A senha deve possuir ao menos uma letra maiúscula.")
    if not any(c.islower() for c in password):
        raise ValueError("A senha deve possuir ao menos uma letra minúscula.")
    if not any(c.isdigit() for c in password):
        raise ValueError("A senha deve possuir ao menos um número.")
    if not any(not c.isalnum() for c in password):
        raise ValueError("A senha deve possuir ao menos um caractere especial.")


def authenticate_user(db: Session, username: str, password: str) -> Optional[User]:
    user = db.scalar(select(User).where(User.username == username, User.active == True))
    if not user or not verify_password(password, user.password_hash):
        if user:
            user.failed_login_count = (user.failed_login_count or 0) + 1
            db.commit()
        return None
    user.failed_login_count = 0
    return user


def get_current_user(request: Request, db: Session) -> Optional[User]:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    user = db.get(User, int(user_id))
    if user and user.active:
        set_audit_context(user.id, request.client.host if request.client else "", request.headers.get("user-agent", ""))
        return user
    request.session.clear()
    return None


def require_user(request: Request, db: Session) -> User:
    user = get_current_user(request, db)
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED)
    return user


def is_admin(user: User) -> bool:
    return user.role == ROLE_ADMIN


def is_super_admin(user: User) -> bool:
    return bool(user.role == ROLE_ADMIN and user.is_super_admin)


def can_operate_tasks(user: User) -> bool:
    return user.role in {ROLE_ADMIN, ROLE_STANDARD}


def can_add_interactions(user: User) -> bool:
    return user.role in {ROLE_ADMIN, ROLE_STANDARD}


def can_export(user: User) -> bool:
    return user.role in VALID_ROLES


def can_edit_master_data(user: User) -> bool:
    return user.role == ROLE_ADMIN


def can_edit(user: User) -> bool:
    """Compatibilidade com templates antigos: somente administradores editam cadastros."""
    return can_edit_master_data(user)


def ensure_admin(user: User) -> None:
    if not is_admin(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ação exclusiva de administrador")


def ensure_super_admin(user: User) -> None:
    if not is_super_admin(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Ação exclusiva do administrador principal")


def ensure_editor(user: User) -> None:
    ensure_admin(user)


def ensure_task_operator(user: User) -> None:
    if not can_operate_tasks(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuário sem permissão para operar tarefas")


def ensure_interaction_user(user: User) -> None:
    if not can_add_interactions(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Usuário sem permissão para registrar interações")


def ensure_csrf(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def validate_csrf(request: Request, token: str) -> None:
    expected = request.session.get("csrf_token")
    if not expected or not hmac.compare_digest(expected, token or ""):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Token CSRF inválido")

