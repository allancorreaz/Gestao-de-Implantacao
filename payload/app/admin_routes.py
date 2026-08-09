from __future__ import annotations

from datetime import datetime
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import log_event
from .auth import (
    ROLE_ADMIN,
    ROLE_BOARD,
    ROLE_READONLY,
    ROLE_STANDARD,
    ensure_admin,
    is_super_admin,
    get_current_user,
    hash_password,
    validate_csrf,
    validate_password_strength,
    verify_password,
)
from .database import get_db
from .models import AccessLog, AuditLog, DatabaseChangeAudit, ImportJob, User

router = APIRouter()
ROLE_LABELS = {
    ROLE_ADMIN: "Administrador — controle total",
    ROLE_STANDARD: "Usuário padrão — opera tarefas e registra interações",
    ROLE_READONLY: "Consulta — somente leitura, filtros e exportações",
    ROLE_BOARD: "Diretoria — somente leitura executiva e exportações",
}


def _helpers():
    from .main import base_context, first_project, templates
    return base_context, first_project, templates


@router.get("/admin/users", response_class=HTMLResponse)
def users_page(request: Request, message: str = "", db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    base_context, _first_project, templates = _helpers()
    users = db.scalars(select(User).order_by(User.full_name, User.id)).all()
    access_logs = db.scalars(select(AccessLog).order_by(AccessLog.created_at.desc()).limit(250)).all()
    manageable_roles = ROLE_LABELS if is_super_admin(user) else {
        key: value for key, value in ROLE_LABELS.items() if key != ROLE_ADMIN
    }
    return templates.TemplateResponse(
        request,
        "admin/users.html",
        base_context(
            request, db, user, users=users, role_labels=ROLE_LABELS,
            manageable_roles=manageable_roles, can_manage_admins=is_super_admin(user),
            access_logs=access_logs, message=message,
        ),
    )


@router.post("/admin/users/add")
def user_add(
    request: Request,
    username: str = Form(...),
    full_name: str = Form(...),
    email: str = Form(""),
    role: str = Form(...),
    organization: str = Form("Cavaguti"),
    password: str = Form(...),
    must_change_password: str | None = Form(None),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    validate_csrf(request, csrf)
    try:
        validate_password_strength(password)
        if role not in ROLE_LABELS:
            raise ValueError("Perfil inválido")
        if role == ROLE_ADMIN and not is_super_admin(user):
            raise ValueError("Somente o administrador principal pode criar outro administrador")
        normalized = username.strip().lower()
        if db.scalar(select(User).where(User.username == normalized)):
            raise ValueError("Já existe um usuário com esse nome de acesso")
        created = User(
            username=normalized,
            full_name=full_name.strip(),
            email=email.strip(),
            password_hash=hash_password(password),
            role=role,
            organization=organization.strip() or "Cavaguti",
            active=True,
            must_change_password=must_change_password == "on",
            is_super_admin=False,
            created_by_id=user.id,
        )
        db.add(created)
        db.flush()
        log_event(db, action="USER_CREATE", entity_type="User", entity_id=created.id,
                  description=f"Usuário {created.username} criado", user=user, request=request)
        db.commit()
        message = "Usuário criado com sucesso."
    except Exception as exc:
        db.rollback()
        message = f"Não foi possível criar: {exc}"
    return RedirectResponse(f"/admin/users?message={quote_plus(message)}", status_code=303)


@router.post("/admin/users/{user_id}/update")
def user_update(
    user_id: int,
    request: Request,
    full_name: str = Form(...),
    email: str = Form(""),
    role: str = Form(...),
    organization: str = Form("Cavaguti"),
    active: str | None = Form(None),
    must_change_password: str | None = Form(None),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    actor = get_current_user(request, db)
    if not actor:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(actor)
    validate_csrf(request, csrf)
    target = db.get(User, user_id)
    if not target:
        return RedirectResponse("/admin/users?message=Usuário+não+encontrado", status_code=303)
    if role not in ROLE_LABELS:
        return RedirectResponse("/admin/users?message=Perfil+inválido", status_code=303)
    if target.is_super_admin and actor.id != target.id:
        return RedirectResponse("/admin/users?message=O+administrador+principal+só+pode+editar+a+própria+conta", status_code=303)
    if (target.role == ROLE_ADMIN or role == ROLE_ADMIN) and not is_super_admin(actor):
        return RedirectResponse("/admin/users?message=Somente+o+administrador+principal+pode+gerenciar+administradores", status_code=303)
    if target.is_super_admin and role != ROLE_ADMIN:
        return RedirectResponse("/admin/users?message=O+administrador+principal+não+pode+perder+o+perfil+ADMIN", status_code=303)
    if target.id == actor.id and active != "on":
        return RedirectResponse("/admin/users?message=Você+não+pode+desativar+seu+próprio+usuário", status_code=303)
    if target.role == ROLE_ADMIN and active != "on":
        active_admins = db.scalars(select(User).where(User.role == ROLE_ADMIN, User.active == True)).all()
        if len(active_admins) <= 1:
            return RedirectResponse("/admin/users?message=O+último+administrador+ativo+não+pode+ser+desativado", status_code=303)
    before = {
        "full_name": target.full_name, "email": target.email, "role": target.role,
        "organization": target.organization, "active": target.active,
        "must_change_password": target.must_change_password,
    }
    target.full_name = full_name.strip()
    target.email = email.strip()
    target.role = role
    target.organization = organization.strip() or "Cavaguti"
    target.active = active == "on"
    target.must_change_password = must_change_password == "on"
    target.updated_at = datetime.utcnow()
    log_event(db, action="USER_UPDATE", entity_type="User", entity_id=target.id,
              description=f"Usuário {target.username} atualizado", user=actor, request=request,
              before=before, after=target)
    db.commit()
    return RedirectResponse("/admin/users?message=Usuário+atualizado", status_code=303)


@router.post("/admin/users/{user_id}/reset-password")
def user_reset_password(
    user_id: int,
    request: Request,
    password: str = Form(...),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    actor = get_current_user(request, db)
    if not actor:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(actor)
    validate_csrf(request, csrf)
    try:
        validate_password_strength(password)
        target = db.get(User, user_id)
        if not target:
            raise ValueError("Usuário não encontrado")
        if target.is_super_admin and actor.id != target.id:
            raise ValueError("A senha do administrador principal não pode ser redefinida por outro usuário")
        if target.role == ROLE_ADMIN and not is_super_admin(actor) and actor.id != target.id:
            raise ValueError("Somente o administrador principal pode redefinir a senha de outro administrador")
        target.password_hash = hash_password(password)
        target.must_change_password = True
        target.failed_login_count = 0
        log_event(db, action="PASSWORD_RESET", entity_type="User", entity_id=target.id,
                  description=f"Senha de {target.username} redefinida pelo administrador",
                  user=actor, request=request)
        db.commit()
        message = "Senha temporária definida. O usuário deverá trocá-la no próximo acesso."
    except Exception as exc:
        db.rollback()
        message = str(exc)
    return RedirectResponse(f"/admin/users?message={quote_plus(message)}", status_code=303)


@router.get("/profile/password", response_class=HTMLResponse)
def password_page(request: Request, message: str = "", db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    base_context, _first_project, templates = _helpers()
    return templates.TemplateResponse(
        request, "admin/change_password.html", base_context(request, db, user, message=message)
    )


@router.post("/profile/password")
def password_change(
    request: Request,
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    validate_csrf(request, csrf)
    try:
        if not verify_password(current_password, user.password_hash):
            raise ValueError("Senha atual incorreta")
        if new_password != confirm_password:
            raise ValueError("A confirmação não corresponde à nova senha")
        validate_password_strength(new_password)
        user.password_hash = hash_password(new_password)
        user.must_change_password = False
        user.updated_at = datetime.utcnow()
        log_event(db, action="PASSWORD_CHANGE", entity_type="User", entity_id=user.id,
                  description="Senha alterada pelo próprio usuário", user=user, request=request)
        db.commit()
        return RedirectResponse("/?message=Senha+alterada+com+sucesso", status_code=303)
    except Exception as exc:
        db.rollback()
        return RedirectResponse(f"/profile/password?message={quote_plus(str(exc))}", status_code=303)


@router.get("/admin/audit", response_class=HTMLResponse)
def audit_page(
    request: Request,
    action: str = "",
    entity_type: str = "",
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    base_context, _first_project, templates = _helpers()
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action == action)
    if entity_type:
        query = query.where(AuditLog.entity_type == entity_type)
    logs = db.scalars(query.order_by(AuditLog.created_at.desc()).limit(500)).all()
    db_logs = db.scalars(select(DatabaseChangeAudit).order_by(DatabaseChangeAudit.changed_at.desc()).limit(300)).all()
    jobs = db.scalars(select(ImportJob).order_by(ImportJob.started_at.desc()).limit(100)).all()
    actions = db.scalars(select(AuditLog.action).distinct().order_by(AuditLog.action)).all()
    entities = db.scalars(select(AuditLog.entity_type).distinct().order_by(AuditLog.entity_type)).all()
    return templates.TemplateResponse(
        request,
        "admin/audit.html",
        base_context(request, db, user, logs=logs, db_logs=db_logs, jobs=jobs,
                     actions=actions, entities=entities, selected_action=action, selected_entity=entity_type),
    )

