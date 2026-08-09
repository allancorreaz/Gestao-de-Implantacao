from __future__ import annotations

from datetime import datetime
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import log_event
from .auth import ensure_admin, ensure_interaction_user, ensure_task_operator, get_current_user, validate_csrf
from .database import get_db
from .models import CRMInteraction, Module, Project, Task, TaskStatusHistory, User

router = APIRouter()


def _helpers():
    from .main import base_context, first_project, templates
    return base_context, first_project, templates


@router.get("/crm", response_class=HTMLResponse)
def crm_page(
    request: Request,
    entity_type: str = "",
    interaction_type: str = "",
    status: str = "",
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    base_context, first_project, templates = _helpers()
    project = first_project(db)
    query = select(CRMInteraction).where(CRMInteraction.project_id == project.id)
    if entity_type:
        query = query.where(CRMInteraction.entity_type == entity_type)
    if interaction_type:
        query = query.where(CRMInteraction.interaction_type == interaction_type)
    if status:
        query = query.where(CRMInteraction.status == status)
    interactions = db.scalars(query.order_by(CRMInteraction.created_at.desc()).limit(500)).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    entity_types = db.scalars(select(CRMInteraction.entity_type).distinct().order_by(CRMInteraction.entity_type)).all()
    return templates.TemplateResponse(
        request,
        "crm.html",
        base_context(
            request, db, user, interactions=interactions, users=users, entity_types=entity_types,
            selected_entity=entity_type, selected_type=interaction_type, selected_status=status,
        ),
    )


@router.post("/crm/add")
def crm_add(
    request: Request,
    entity_type: str = Form(...),
    entity_id: int = Form(...),
    interaction_type: str = Form("OBSERVACAO"),
    subject: str = Form(""),
    content: str = Form(...),
    assigned_to_id: str = Form(""),
    parent_id: str = Form(""),
    return_to: str = Form("/crm"),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_interaction_user(user)
    validate_csrf(request, csrf)
    _base_context, first_project, _templates = _helpers()
    project = first_project(db)
    interaction = CRMInteraction(
        project_id=project.id,
        entity_type=entity_type.strip().upper(),
        entity_id=entity_id,
        interaction_type=interaction_type,
        subject=subject.strip(),
        content=content.strip(),
        status="ABERTA",
        parent_id=int(parent_id) if parent_id.isdigit() else None,
        created_by_id=user.id,
        assigned_to_id=int(assigned_to_id) if assigned_to_id.isdigit() else None,
    )
    db.add(interaction)
    db.flush()
    log_event(db, action="CRM_ADD", entity_type=interaction.entity_type, entity_id=entity_id,
              description=f"{interaction.interaction_type}: {interaction.subject or interaction.content[:80]}",
              user=user, request=request, project_id=project.id)
    db.commit()
    return RedirectResponse(return_to if return_to.startswith("/") else "/crm", status_code=303)


@router.post("/crm/{interaction_id}/status")
def crm_status(
    interaction_id: int,
    request: Request,
    status: str = Form(...),
    return_to: str = Form("/crm"),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_interaction_user(user)
    validate_csrf(request, csrf)
    interaction = db.get(CRMInteraction, interaction_id)
    if not interaction:
        return RedirectResponse("/crm", status_code=303)
    if user.role != "ADMIN" and interaction.assigned_to_id not in {None, user.id} and interaction.created_by_id != user.id:
        return RedirectResponse("/crm?message=Você+não+pode+alterar+este+registro", status_code=303)
    old = interaction.status
    interaction.status = status
    interaction.updated_at = datetime.utcnow()
    log_event(db, action="CRM_STATUS", entity_type="CRMInteraction", entity_id=interaction.id,
              description=f"Status {old} → {status}", user=user, request=request,
              project_id=interaction.project_id, before={"status": old}, after={"status": status})
    db.commit()
    return RedirectResponse(return_to if return_to.startswith("/") else "/crm", status_code=303)


@router.get("/tasks/{task_id}", response_class=HTMLResponse)
def task_detail(task_id: int, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    base_context, _first_project, templates = _helpers()
    task = db.get(Task, task_id)
    if not task:
        return RedirectResponse("/tasks", status_code=303)
    interactions = db.scalars(
        select(CRMInteraction)
        .where(CRMInteraction.entity_type == "TASK", CRMInteraction.entity_id == task.id)
        .order_by(CRMInteraction.created_at.desc())
    ).all()
    history = db.scalars(
        select(TaskStatusHistory).where(TaskStatusHistory.task_id == task.id).order_by(TaskStatusHistory.changed_at.desc())
    ).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    return templates.TemplateResponse(
        request,
        "task_detail.html",
        base_context(request, db, user, task=task, interactions=interactions, history=history, users=users),
    )


@router.post("/tasks/{task_id}/claim")
def task_claim(
    task_id: int,
    request: Request,
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_task_operator(user)
    validate_csrf(request, csrf)
    task = db.get(Task, task_id)
    if not task:
        return RedirectResponse("/tasks", status_code=303)
    if task.responsible_id and task.responsible_id != user.id and user.role != "ADMIN":
        return RedirectResponse(f"/tasks/{task.id}?message=Esta+tarefa+já+possui+responsável", status_code=303)
    old_status = task.status
    task.responsible_id = user.id
    task.claimed_at = task.claimed_at or datetime.utcnow()
    if task.status == "ABERTA":
        task.status = "ASSUMIDA"
    db.add(TaskStatusHistory(task_id=task.id, old_status=old_status, new_status=task.status,
                             comment="Tarefa assumida", changed_by_id=user.id))
    log_event(db, action="TASK_CLAIM", entity_type="Task", entity_id=task.id,
              description=f"Tarefa assumida por {user.full_name}", user=user, request=request, project_id=task.project_id)
    db.commit()
    return RedirectResponse(f"/tasks/{task.id}", status_code=303)


@router.post("/tasks/{task_id}/assign")
def task_assign(
    task_id: int,
    request: Request,
    responsible_id: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    validate_csrf(request, csrf)
    task = db.get(Task, task_id)
    if not task:
        return RedirectResponse("/tasks", status_code=303)
    old = task.responsible_id
    task.responsible_id = int(responsible_id) if responsible_id.isdigit() else None
    task.claimed_at = datetime.utcnow() if task.responsible_id else None
    log_event(db, action="TASK_ASSIGN", entity_type="Task", entity_id=task.id,
              description=f"Responsável alterado de {old} para {task.responsible_id}", user=user, request=request,
              project_id=task.project_id, before={"responsible_id": old}, after={"responsible_id": task.responsible_id})
    db.commit()
    return RedirectResponse(f"/tasks/{task.id}", status_code=303)

