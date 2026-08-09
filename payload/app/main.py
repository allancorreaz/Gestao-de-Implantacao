from __future__ import annotations

import csv
import hashlib
import html
import io
import os
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus

from fastapi import Depends, FastAPI, File, Form, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import select
from markupsafe import Markup
from sqlalchemy.orm import Session
from starlette.middleware.sessions import SessionMiddleware

from .auth import (
    authenticate_user,
    can_edit,
    can_add_interactions,
    can_operate_tasks,
    is_admin,
    ensure_csrf,
    ensure_editor,
    ensure_interaction_user,
    ensure_task_operator,
    get_current_user,
    validate_csrf,
)
from .database import Base, SessionLocal, engine, get_db, database_backend
from .audit import log_event
from .metrics import dashboard_metrics, module_progress, module_status, project_progress
from .models import (
    AccessLog,
    ApprovalCriterion,
    CRMInteraction,
    DataValidationRecord,
    DecisionRecord,
    Dependency,
    ImplementationActivity,
    ImplementationStage,
    ImportBatch,
    Module,
    PendingItem,
    Project,
    Task,
    TaskStatusHistory,
    Ticket,
    TicketAttachment,
    TicketMovement,
    User,
    ValidationItem,
)
from .seed_data import seed_database
from .migrations import apply_lightweight_migrations
from .services import (
    DONE_TICKET_STATUSES,
    OPEN_TICKET_STATUSES,
    activity_progress,
    activity_status,
    import_methodology,
    import_tickets_file,
    infer_module,
    module_metrics_bulk,
    parse_bool,
    parse_datetime_value,
    stage_metrics_bulk,
    upgrade_imported_ticket_histories,
)
from .xlsx_utils import build_xlsx
from .exports import full_report_xlsx, ticket_template_xlsx, tickets_export_csv, tickets_export_xlsx

BASE_DIR = Path(__file__).resolve().parent
app = FastAPI(title=os.getenv("APP_NAME", "Centro de Controle da Implantação"))
app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv("SECRET_KEY", "dev-secret-change-me"),
    same_site="lax",
    https_only=os.getenv("HTTPS_ONLY", "false").lower() == "true",
    max_age=60 * 60 * 12,
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")

ATTACHMENTS_DIR = Path(os.getenv("ATTACHMENTS_DIR", str(BASE_DIR.parent / "data" / "attachments"))).resolve()
MAX_ATTACHMENT_MB = max(1, int(os.getenv("MAX_ATTACHMENT_MB", "50")))
MAX_ATTACHMENT_BYTES = MAX_ATTACHMENT_MB * 1024 * 1024

from fastapi.templating import Jinja2Templates

templates = Jinja2Templates(directory=BASE_DIR / "templates")

STATUS_LABELS = {
    "NAO_INICIADO": "Não iniciado",
    "EM_ANDAMENTO": "Em andamento",
    "BLOQUEADO": "Bloqueado",
    "BLOQUEADO_DEPENDENCIA": "Bloqueado por dependência",
    "AGUARDANDO_APROVACAO": "Aguardando aprovação",
    "NAO_APLICAVEL": "Não aplicável",
    "CONCLUIDO": "Concluído",
    "ABERTA": "Aberta",
    "ASSUMIDA": "Assumida",
    "CANCELADA": "Cancelada",
    "AGUARDANDO": "Aguardando",
    "CONCLUIDA": "Concluída",
    "RESOLVIDA": "Resolvida",
    "PENDENTE": "Pendente",
    "EM_VALIDACAO": "Em validação",
    "VALIDADO": "Validado",
    "COM_ERRO": "Com erro",
    "APLICADA": "Aplicada",
    "REVISAO": "Em revisão",
    "ABERTO": "Aberto",
    "EM_ATENDIMENTO": "Em atendimento",
    "AGUARDANDO_FLEX": "Aguardando Flex Smart",
    "AGUARDANDO_CAVAGUTI": "Aguardando Cavaguti",
    "REABERTO": "Reaberto",
    "RESOLVIDO": "Resolvido",
    "FECHADO": "Fechado",
    "CANCELADO": "Cancelado",
    "FLEX_SMART": "Flex Smart",
    "CAVAGUTI": "Cavaguti",
    "DIRETORIA": "Diretoria",
    "NINGUEM": "Ninguém",
    "ABERTURA": "Abertura",
    "RESPOSTA": "Resposta",
    "SOLICITACAO": "Solicitação",
    "REUNIAO": "Reunião",
    "ENCERRAMENTO": "Encerramento",
}


def status_label(value: str) -> str:
    return STATUS_LABELS.get(value, value.replace("_", " ").title())


def status_class(value: str) -> str:
    if value in {"CONCLUIDO", "CONCLUIDA", "VALIDADO", "RESOLVIDA", "RESOLVIDO", "FECHADO", "APLICADA"}:
        return "status-success"
    if value in {"BLOQUEADO", "BLOQUEADO_DEPENDENCIA", "COM_ERRO", "BLOQUEADA"}:
        return "status-danger"
    if value in {"EM_ANDAMENTO", "ASSUMIDA", "EM_VALIDACAO", "AGUARDANDO", "REVISAO", "AGUARDANDO_APROVACAO", "ABERTO", "EM_ATENDIMENTO", "AGUARDANDO_FLEX", "AGUARDANDO_CAVAGUTI", "REABERTO"}:
        return "status-warning"
    if value in {"NAO_APLICAVEL", "CANCELADA", "CANCELADO"}:
        return "status-muted"
    return "status-neutral"


def priority_class(value: str) -> str:
    return {
        "CRITICA": "priority-critical",
        "ALTA": "priority-high",
        "MEDIA": "priority-medium",
        "BAIXA": "priority-low",
    }.get(value, "priority-medium")


def fmt_date(value) -> str:
    if not value:
        return "—"
    if isinstance(value, datetime):
        return value.strftime("%d/%m/%Y %H:%M")
    return value.strftime("%d/%m/%Y")




def format_ticket_text(value: str | None) -> Markup:
    """Renderiza textos importados sem alterar o conteúdo original armazenado.

    Separa cabeçalhos de e-mail, saudações, assinaturas e blocos extensos em
    parágrafos legíveis. Todo texto é escapado antes de gerar HTML.
    """
    raw = str(value or "").replace("\r\n", "\n").replace("\r", "\n").strip()
    if not raw:
        return Markup('<p class="muted-text">Sem texto informado.</p>')
    raw = re.sub(r"[ \t]+", " ", raw)
    raw = re.sub(r"\n{3,}", "\n\n", raw)
    # Cria quebras em cabeçalhos típicos de e-mail e marcadores operacionais.
    raw = re.sub(r"(?i)(?<!\n)(?=(?:de|from|para|to|enviado|sent|assunto|subject|cc):\s)", "\n", raw)
    raw = re.sub(r"(?i)(?<!\n)(?=(?:olá|ola|bom dia|boa tarde|boa noite|prezado|prezada)[,!:. ]+)", "\n", raw)
    raw = re.sub(r"(?<!\n)(?=(?:Atenciosamente|Att\.|Cordialmente|Abraços)[,:]?)", "\n\n", raw, flags=re.I)
    raw = re.sub(r"(?<!\n)(?=\d+[.)]\s+)", "\n", raw)
    # Se o texto veio em uma linha única, usa pontuação como limite de parágrafo.
    if raw.count("\n") < 2 and len(raw) > 320:
        raw = re.sub(r"(?<=[.!?])\s+(?=[A-ZÁÉÍÓÚÂÊÔÃÕÇ0-9])", "\n\n", raw)
    blocks = [b.strip() for b in re.split(r"\n\s*\n|\n", raw) if b.strip()]
    html_parts=[]
    header_re=re.compile(r"(?i)^(de|from|para|to|enviado|sent|assunto|subject|cc):")
    for block in blocks:
        escaped=html.escape(block)
        cls='ticket-text-email-header' if header_re.match(block) else 'ticket-text-paragraph'
        html_parts.append(f'<p class="{cls}">{escaped}</p>')
    return Markup("".join(html_parts))


def movement_is_email(value: str | None, author: str | None = None) -> bool:
    text = str(value or "")
    return bool(re.search(r"(?im)^(de|from|para|to|enviado|sent|assunto|subject|cc):\s", text)) or "@" in str(author or "")

def fmt_size(value: int | None) -> str:
    size = max(0, int(value or 0))
    units = ("B", "KB", "MB", "GB")
    amount = float(size)
    for unit in units:
        if amount < 1024 or unit == units[-1]:
            return f"{amount:.0f} {unit}" if unit == "B" else f"{amount:.1f} {unit}"
        amount /= 1024
    return f"{size} B"


templates.env.filters["status_label"] = status_label
templates.env.filters["status_class"] = status_class
templates.env.filters["priority_class"] = priority_class
templates.env.filters["fmt_date"] = fmt_date
templates.env.filters["fmt_size"] = fmt_size
templates.env.filters["format_ticket_text"] = format_ticket_text
templates.env.globals["movement_is_email"] = movement_is_email


@app.on_event("startup")
def startup() -> None:
    Base.metadata.create_all(bind=engine)
    apply_lightweight_migrations(engine)
    with SessionLocal() as db:
        seed_database(db)
        project = db.scalar(select(Project).order_by(Project.id).limit(1))
        has_stages = db.scalar(select(ImplementationStage.id).limit(1))
        bundled_model = BASE_DIR.parent / "data" / "MODELO_IMPLANTACAO.xlsx"
        if project and not has_stages and bundled_model.exists():
            import_methodology(db, project.id, bundled_model.read_bytes(), bundled_model.name)
        upgrade_imported_ticket_histories(db)
        from .governance_routes import ensure_weekly_snapshot
        ensure_weekly_snapshot(db)


def parse_date(value: str | None) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def first_project(db: Session) -> Project:
    project = db.scalar(select(Project).order_by(Project.id).limit(1))
    if not project:
        raise RuntimeError("Projeto não encontrado")
    return project



def _safe_original_filename(value: str | None) -> str:
    original = Path(value or "arquivo").name.strip() or "arquivo"
    return re.sub(r"[\x00-\x1f<>:\"/\\|?*]", "_", original)[:300]


def _store_ticket_upload(ticket_id: int, upload: UploadFile) -> dict[str, object]:
    """Armazena o arquivo fora da pasta pública e devolve metadados auditáveis."""
    original_name = _safe_original_filename(upload.filename)
    suffixes = "".join(Path(original_name).suffixes)
    safe_suffix = re.sub(r"[^A-Za-z0-9._-]", "", suffixes)[-30:]
    stored_name = f"{uuid.uuid4().hex}{safe_suffix}"
    target_dir = ATTACHMENTS_DIR / str(ticket_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / stored_name
    digest = hashlib.sha256()
    size = 0
    try:
        with target.open("wb") as destination:
            while True:
                chunk = upload.file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_ATTACHMENT_BYTES:
                    raise ValueError(
                        f"O arquivo {original_name} excede o limite de {MAX_ATTACHMENT_MB} MB."
                    )
                digest.update(chunk)
                destination.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    finally:
        upload.file.close()

    return {
        "original_name": original_name,
        "stored_name": stored_name,
        "relative_path": f"{ticket_id}/{stored_name}",
        "content_type": (upload.content_type or "application/octet-stream")[:180],
        "size_bytes": size,
        "sha256": digest.hexdigest(),
    }


def page_user(request: Request, db: Session):
    user = get_current_user(request, db)
    if not user:
        return None, RedirectResponse("/login", status_code=303)
    return user, None


def base_context(request: Request, db: Session, user: User, **extra):
    project = first_project(db)
    return {
        "request": request,
        "user": user,
        "editable": can_edit(user),
        "is_admin": is_admin(user),
        "can_operate_tasks": can_operate_tasks(user),
        "can_add_interactions": can_add_interactions(user),
        "database_backend": database_backend(),
        "csrf_token": ensure_csrf(request),
        "project": project,
        "project_progress": project_progress(db, project.id),
        **extra,
    }


@app.get("/health")
def health(db: Session = Depends(get_db)):
    """Endpoint simples para monitoramento do serviço e testes de implantação."""
    db.execute(select(1))
    version_file = BASE_DIR.parent / "VERSION"
    version = version_file.read_text(encoding="utf-8").strip() if version_file.exists() else "dev"
    return {
        "status": "ok",
        "application": app.title,
        "version": version,
        "database": database_backend(),
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    if get_current_user(request, db):
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "login.html", {"error": None})


@app.post("/login", response_class=HTMLResponse)
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    attempted_username = username.strip().lower()
    user = authenticate_user(db, attempted_username, password)
    if not user:
        target = db.scalar(select(User).where(User.username == attempted_username))
        db.add(AccessLog(
            user_id=target.id if target else None,
            username_attempted=attempted_username,
            event_type="LOGIN",
            success=False,
            ip_address=request.client.host if request.client else "",
            user_agent=request.headers.get("user-agent", ""),
            details="Credenciais inválidas ou usuário inativo",
        ))
        db.commit()
        return templates.TemplateResponse(
            request,
            "login.html",
            {"error": "Usuário ou senha inválidos."},
            status_code=400,
        )
    request.session.clear()
    request.session["user_id"] = user.id
    ensure_csrf(request)
    user.last_login_at = datetime.utcnow()
    user.last_login_ip = request.client.host if request.client else ""
    db.add(AccessLog(
        user_id=user.id,
        username_attempted=user.username,
        event_type="LOGIN",
        success=True,
        ip_address=user.last_login_ip,
        user_agent=request.headers.get("user-agent", ""),
        details="Acesso autenticado",
    ))
    project = db.scalar(select(Project).order_by(Project.id).limit(1))
    log_event(db, action="LOGIN", entity_type="User", entity_id=user.id,
              description=f"Login de {user.username}", user=user, request=request,
              project_id=project.id if project else None)
    db.commit()
    return RedirectResponse("/profile/password" if user.must_change_password else "/", status_code=303)


@app.post("/logout")
def logout(request: Request, csrf: str = Form(..., alias="_csrf"), db: Session = Depends(get_db)):
    validate_csrf(request, csrf)
    user = get_current_user(request, db)
    if user:
        project = db.scalar(select(Project).order_by(Project.id).limit(1))
        user.last_logout_at = datetime.utcnow()
        db.add(AccessLog(
            user_id=user.id,
            username_attempted=user.username,
            event_type="LOGOUT",
            success=True,
            ip_address=request.client.host if request.client else "",
            user_agent=request.headers.get("user-agent", ""),
            details="Saída voluntária do portal",
        ))
        log_event(db, action="LOGOUT", entity_type="User", entity_id=user.id,
                  description=f"Logout de {user.username}", user=user, request=request,
                  project_id=project.id if project else None)
        db.commit()
    request.session.clear()
    return RedirectResponse("/login", status_code=303)


@app.get("/", response_class=HTMLResponse)
def dashboard(request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    metrics = dashboard_metrics(db, project.id)
    recent_decisions = db.scalars(
        select(DecisionRecord)
        .where(DecisionRecord.project_id == project.id)
        .order_by(DecisionRecord.decision_date.desc(), DecisionRecord.id.desc())
        .limit(5)
    ).all()
    critical_pendencies = db.scalars(
        select(PendingItem)
        .where(PendingItem.project_id == project.id, PendingItem.status != "RESOLVIDA")
        .order_by(PendingItem.blocks_go_live.desc(), PendingItem.id.desc())
        .limit(8)
    ).all()
    return templates.TemplateResponse(
        request,
        "dashboard.html",
        base_context(
            request,
            db,
            user,
            metrics=metrics,
            recent_decisions=recent_decisions,
            critical_pendencies=critical_pendencies,
        ),
    )


@app.get("/modules", response_class=HTMLResponse)
def modules_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    rows = module_metrics_bulk(db, project.id)
    return templates.TemplateResponse(request, "modules.html", base_context(request, db, user, modules=rows))


@app.get("/modules/{module_id}", response_class=HTMLResponse)
def module_detail(module_id: int, request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    module = db.get(Module, module_id)
    if not module:
        return RedirectResponse("/modules", status_code=303)
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    validations = db.scalars(
        select(ValidationItem).where(ValidationItem.module_id == module_id).order_by(ValidationItem.category, ValidationItem.id)
    ).all()
    criteria = db.scalars(
        select(ApprovalCriterion).where(ApprovalCriterion.module_id == module_id).order_by(ApprovalCriterion.id)
    ).all()
    grouped = {}
    for item in validations:
        grouped.setdefault(item.category, []).append(item)
    pendencies = db.scalars(
        select(PendingItem).where(PendingItem.module_id == module_id).order_by(PendingItem.id.desc())
    ).all()
    tasks = db.scalars(select(Task).where(Task.module_id == module_id).order_by(Task.id.desc())).all()
    tickets = db.scalars(
        select(Ticket).where(Ticket.module_id == module_id).order_by(Ticket.updated_at.desc()).limit(12)
    ).all()
    return templates.TemplateResponse(
        request,
        "module_detail.html",
        base_context(
            request,
            db,
            user,
            module=module,
            module_progress=module_progress(db, module.id),
            computed_status=module_status(db, module.id),
            validation_groups=grouped,
            criteria=criteria,
            pendencies=pendencies,
            tasks=tasks,
            tickets=tickets,
            users=users,
        ),
    )


@app.post("/modules/{module_id}/update")
def module_update(
    module_id: int,
    request: Request,
    cavaguti_owner_id: int = Form(...),
    flex_owner_id: int = Form(...),
    due_date: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    module = db.get(Module, module_id)
    if module:
        module.cavaguti_owner_id = cavaguti_owner_id
        module.flex_owner_id = flex_owner_id
        module.due_date = parse_date(due_date)
        db.commit()
    return RedirectResponse(f"/modules/{module_id}", status_code=303)


@app.post("/validation-items/{item_id}/toggle")
def toggle_validation(
    item_id: int,
    request: Request,
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    item = db.get(ValidationItem, item_id)
    if item:
        item.completed = not item.completed
        item.completed_at = datetime.utcnow() if item.completed else None
        item.responsible_user_id = item.responsible_user_id or user.id
        db.commit()
        return RedirectResponse(f"/modules/{item.module_id}", status_code=303)
    return RedirectResponse("/modules", status_code=303)


@app.post("/approval-criteria/{criterion_id}/toggle")
def toggle_criterion(
    criterion_id: int,
    request: Request,
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    criterion = db.get(ApprovalCriterion, criterion_id)
    if criterion:
        criterion.completed = not criterion.completed
        criterion.approver_id = criterion.approver_id or user.id
        db.commit()
        return RedirectResponse(f"/modules/{criterion.module_id}", status_code=303)
    return RedirectResponse("/modules", status_code=303)


@app.get("/validations", response_class=HTMLResponse)
def validations_page(
    request: Request,
    entity: str = "",
    status: str = "",
    db: Session = Depends(get_db),
):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    query = select(DataValidationRecord).where(DataValidationRecord.project_id == project.id)
    if entity:
        query = query.where(DataValidationRecord.entity_type == entity)
    if status:
        query = query.where(DataValidationRecord.status == status)
    records = db.scalars(query.order_by(DataValidationRecord.entity_type, DataValidationRecord.record_identifier)).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    entity_types = db.scalars(
        select(DataValidationRecord.entity_type)
        .where(DataValidationRecord.project_id == project.id)
        .distinct()
        .order_by(DataValidationRecord.entity_type)
    ).all()
    totals = {
        "total": len(records),
        "validated": sum(1 for x in records if x.status == "VALIDADO"),
        "pending": sum(1 for x in records if x.status == "PENDENTE"),
        "errors": sum(x.found_issues for x in records),
    }
    return templates.TemplateResponse(
        request,
        "validations.html",
        base_context(
            request,
            db,
            user,
            records=records,
            users=users,
            entity_types=entity_types,
            selected_entity=entity,
            selected_status=status,
            totals=totals,
        ),
    )


@app.post("/validations/add")
def validation_add(
    request: Request,
    entity_type: str = Form(...),
    record_identifier: str = Form(...),
    description: str = Form(""),
    assigned_to_id: int = Form(...),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    project = first_project(db)
    db.add(
        DataValidationRecord(
            project_id=project.id,
            entity_type=entity_type.strip().upper(),
            record_identifier=record_identifier.strip(),
            description=description.strip(),
            assigned_to_id=assigned_to_id,
        )
    )
    db.commit()
    return RedirectResponse("/validations", status_code=303)


@app.post("/validations/{record_id}/update")
def validation_update(
    record_id: int,
    request: Request,
    status: str = Form(...),
    found_issues: int = Form(0),
    notes: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    record = db.get(DataValidationRecord, record_id)
    if record:
        record.status = status
        record.found_issues = max(found_issues, 0)
        record.notes = notes
        record.updated_at = datetime.utcnow()
        db.commit()
    return RedirectResponse("/validations", status_code=303)


@app.get("/tasks", response_class=HTMLResponse)
def tasks_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    tasks = db.scalars(select(Task).where(Task.project_id == project.id).order_by(Task.id.desc())).all()
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    return templates.TemplateResponse(
        request,
        "tasks.html", base_context(request, db, user, tasks=tasks, modules=modules, users=users)
    )


@app.post("/tasks/add")
def task_add(
    request: Request,
    title: str = Form(...),
    module_id: int = Form(...),
    responsible_id: str = Form(""),
    priority: str = Form(...),
    impact: str = Form(...),
    due_date: str = Form(""),
    blocks_go_live: Optional[str] = Form(None),
    description: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    project = first_project(db)
    db.add(
        Task(
            project_id=project.id,
            module_id=module_id,
            title=title,
            description=description,
            status="ABERTA",
            priority=priority,
            impact=impact,
            responsible_id=int(responsible_id) if str(responsible_id).strip() else None,
            created_by_id=user.id,
            due_date=parse_date(due_date),
            blocks_go_live=blocks_go_live == "on",
        )
    )
    db.commit()
    return RedirectResponse("/tasks", status_code=303)


@app.post("/tasks/{task_id}/status")
def task_status(
    task_id: int,
    request: Request,
    status: str = Form(...),
    comment: str = Form(""),
    return_to: str = Form("/tasks"),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_task_operator(user)
    validate_csrf(request, csrf)
    task = db.get(Task, task_id)
    allowed = {"ABERTA", "ASSUMIDA", "EM_ANDAMENTO", "AGUARDANDO", "CONCLUIDA", "CANCELADA"}
    if task and status in allowed:
        if user.role != "ADMIN" and task.responsible_id not in {None, user.id}:
            return RedirectResponse(f"/tasks/{task.id}?message=Você+não+é+o+responsável+por+esta+tarefa", status_code=303)
        old_status = task.status
        if task.responsible_id is None:
            task.responsible_id = user.id
            task.claimed_at = datetime.utcnow()
        task.status = status
        task.completed_at = datetime.utcnow() if status == "CONCLUIDA" else None
        task.updated_at = datetime.utcnow()
        db.add(TaskStatusHistory(task_id=task.id, old_status=old_status, new_status=status,
                                 comment=comment.strip(), changed_by_id=user.id))
        log_event(db, action="TASK_STATUS", entity_type="Task", entity_id=task.id,
                  description=f"Status {old_status} → {status}. {comment.strip()}",
                  user=user, request=request, project_id=task.project_id,
                  before={"status": old_status}, after={"status": status})
        db.commit()
    return RedirectResponse(return_to if return_to.startswith("/") else "/tasks", status_code=303)


@app.get("/pendencies", response_class=HTMLResponse)
def pendencies_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    pendencies = db.scalars(
        select(PendingItem).where(PendingItem.project_id == project.id).order_by(PendingItem.id.desc())
    ).all()
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    return templates.TemplateResponse(
        request,
        "pendencies.html",
        base_context(request, db, user, pendencies=pendencies, modules=modules, users=users),
    )


@app.post("/pendencies/add")
def pendency_add(
    request: Request,
    title: str = Form(...),
    module_id: int = Form(...),
    responsible_id: int = Form(...),
    priority: str = Form(...),
    impact: str = Form(...),
    classification: str = Form(...),
    due_date: str = Form(""),
    blocks_go_live: Optional[str] = Form(None),
    description: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    project = first_project(db)
    db.add(
        PendingItem(
            project_id=project.id,
            module_id=module_id,
            title=title,
            description=description,
            status="ABERTA",
            priority=priority,
            impact=impact,
            classification=classification,
            responsible_id=responsible_id,
            due_date=parse_date(due_date),
            blocks_go_live=blocks_go_live == "on",
        )
    )
    db.commit()
    return RedirectResponse("/pendencies", status_code=303)


@app.post("/pendencies/{item_id}/status")
def pendency_status(
    item_id: int,
    request: Request,
    status: str = Form(...),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    item = db.get(PendingItem, item_id)
    if item:
        item.status = status
        db.commit()
    return RedirectResponse("/pendencies", status_code=303)


@app.get("/imports", response_class=HTMLResponse)
def imports_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    imports = db.scalars(
        select(ImportBatch).where(ImportBatch.project_id == project.id).order_by(ImportBatch.id.desc())
    ).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    return templates.TemplateResponse(
        request,
        "imports.html", base_context(request, db, user, imports=imports, users=users)
    )


@app.post("/imports/add")
def import_add(
    request: Request,
    entity_type: str = Form(...),
    file_name: str = Form(""),
    source_count: int = Form(0),
    imported_count: int = Form(0),
    error_count: int = Form(0),
    status: str = Form(...),
    responsible_id: int = Form(...),
    notes: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    project = first_project(db)
    db.add(
        ImportBatch(
            project_id=project.id,
            entity_type=entity_type,
            file_name=file_name,
            source_count=max(source_count, 0),
            imported_count=max(imported_count, 0),
            error_count=max(error_count, 0),
            status=status,
            responsible_id=responsible_id,
            started_at=datetime.utcnow(),
            finished_at=datetime.utcnow() if status == "CONCLUIDA" else None,
            notes=notes,
        )
    )
    db.commit()
    return RedirectResponse("/imports", status_code=303)


@app.get("/decisions", response_class=HTMLResponse)
def decisions_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    decisions = db.scalars(
        select(DecisionRecord)
        .where(DecisionRecord.project_id == project.id)
        .order_by(DecisionRecord.decision_date.desc(), DecisionRecord.id.desc())
    ).all()
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    return templates.TemplateResponse(
        request,
        "decisions.html",
        base_context(request, db, user, decisions=decisions, modules=modules, users=users),
    )


@app.post("/decisions/add")
def decision_add(
    request: Request,
    title: str = Form(...),
    module_id: int = Form(...),
    decision: str = Form(...),
    reason: str = Form(""),
    impact: str = Form(...),
    decided_by_id: int = Form(...),
    decision_date: str = Form(...),
    status: str = Form(...),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    project = first_project(db)
    db.add(
        DecisionRecord(
            project_id=project.id,
            module_id=module_id,
            title=title,
            decision=decision,
            reason=reason,
            impact=impact,
            decided_by_id=decided_by_id,
            decision_date=parse_date(decision_date) or date.today(),
            status=status,
        )
    )
    db.commit()
    return RedirectResponse("/decisions", status_code=303)


@app.get("/dependencies", response_class=HTMLResponse)
def dependencies_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    dependencies = db.scalars(
        select(Dependency).where(Dependency.project_id == project.id).order_by(Dependency.id)
    ).all()
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    return templates.TemplateResponse(
        request,
        "dependencies.html",
        base_context(request, db, user, dependencies=dependencies, modules=modules),
    )


@app.post("/dependencies/add")
def dependency_add(
    request: Request,
    predecessor_module_id: int = Form(...),
    successor_module_id: int = Form(...),
    description: str = Form(""),
    is_critical: Optional[str] = Form(None),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    project = first_project(db)
    if predecessor_module_id != successor_module_id:
        db.add(
            Dependency(
                project_id=project.id,
                predecessor_module_id=predecessor_module_id,
                successor_module_id=successor_module_id,
                description=description,
                is_critical=is_critical == "on",
            )
        )
        db.commit()
    return RedirectResponse("/dependencies", status_code=303)


@app.get("/responsibilities", response_class=HTMLResponse)
def responsibilities_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.organization, User.full_name)).all()
    tasks = db.scalars(select(Task).where(Task.project_id == project.id)).all()
    pendencies = db.scalars(select(PendingItem).where(PendingItem.project_id == project.id)).all()
    rows = []
    for member in users:
        assigned = [x for x in [*tasks, *pendencies] if x.responsible_id == member.id]
        open_count = sum(1 for x in assigned if x.status not in {"CONCLUIDA", "CONCLUIDO", "RESOLVIDA", "RESOLVIDO"})
        done_count = len(assigned) - open_count
        rows.append({"user": member, "open": open_count, "done": done_count, "total": len(assigned)})
    return templates.TemplateResponse(
        request,
        "responsibilities.html",
        base_context(request, db, user, modules=modules, responsibility_rows=rows),
    )


@app.get("/export/summary.csv")
def export_summary(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    project = first_project(db)
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    output = io.StringIO()
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Módulo", "Status", "Progresso", "Responsável Cavaguti", "Responsável Flex", "Prazo"])
    for module in modules:
        writer.writerow([
            module.name,
            status_label(module.status),
            f"{module_progress(db, module.id)}%",
            module.cavaguti_owner.full_name if module.cavaguti_owner else "",
            module.flex_owner.full_name if module.flex_owner else "",
            fmt_date(module.due_date),
        ])
    response = StreamingResponse(iter([output.getvalue()]), media_type="text/csv; charset=utf-8")
    response.headers["Content-Disposition"] = "attachment; filename=resumo_implantacao.csv"
    return response


def _xlsx_response(content: bytes, filename: str) -> Response:
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/methodology", response_class=HTMLResponse)
def methodology_page(
    request: Request,
    stage: int = -1,
    task_type: str = "",
    sector: str = "",
    status: str = "",
    q: str = "",
    db: Session = Depends(get_db),
):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    stage_rows = stage_metrics_bulk(db, project.id)
    activities = db.scalars(
        select(ImplementationActivity)
        .where(ImplementationActivity.project_id == project.id)
        .order_by(ImplementationActivity.display_order)
    ).all()
    tickets = db.scalars(select(Ticket).where(Ticket.project_id == project.id)).all()
    tickets_by_activity: dict[int, list[Ticket]] = {}
    for ticket in tickets:
        if ticket.activity_id:
            tickets_by_activity.setdefault(ticket.activity_id, []).append(ticket)

    filtered = []
    for activity in activities:
        computed = activity_status(activity, tickets_by_activity.get(activity.id, []))
        if stage >= 0 and activity.stage.stage_number != stage:
            continue
        if task_type and activity.task_type != task_type:
            continue
        if sector and activity.sector != sector:
            continue
        if status and computed != status:
            continue
        if q and q.lower() not in " ".join([
            activity.external_task_id,
            activity.title,
            activity.task_type,
            activity.sector,
            activity.agenda,
        ]).lower():
            continue
        filtered.append({
            "activity": activity,
            "status": computed,
            "progress": activity_progress(activity, tickets_by_activity.get(activity.id, [])),
            "ticket_count": len(tickets_by_activity.get(activity.id, [])),
        })

    types = sorted({item.task_type for item in activities if item.task_type})
    sectors = sorted({item.sector for item in activities if item.sector})
    return templates.TemplateResponse(
        request,
        "methodology.html",
        base_context(
            request,
            db,
            user,
            stage_rows=stage_rows,
            activities=filtered,
            types=types,
            sectors=sectors,
            selected_stage=stage,
            selected_type=task_type,
            selected_sector=sector,
            selected_status=status,
            search=q,
            import_message=request.query_params.get("message", ""),
        ),
    )


@app.post("/methodology/import")
async def methodology_import(
    request: Request,
    file: UploadFile = File(...),
    replace: Optional[str] = Form(None),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        return RedirectResponse("/methodology?message=Envie+um+arquivo+XLSX+válido.", status_code=303)
    project = first_project(db)
    try:
        result = import_methodology(db, project.id, await file.read(), file.filename, replace == "on")
        message = (
            f'Modelo importado: {result["stages_total"]} etapas e '
            f'{result["activities_total"]} atividades processadas.'
        )
    except Exception as exc:
        message = f"Falha na importação: {exc}"
    from urllib.parse import quote_plus
    return RedirectResponse(f"/methodology?message={quote_plus(message)}", status_code=303)


@app.get("/stages/{stage_id}", response_class=HTMLResponse)
def stage_detail(stage_id: int, request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    stage_obj = db.get(ImplementationStage, stage_id)
    if not stage_obj:
        return RedirectResponse("/methodology", status_code=303)
    project = first_project(db)
    row = next((item for item in stage_metrics_bulk(db, project.id) if item["stage"].id == stage_id), None)
    activities = db.scalars(
        select(ImplementationActivity)
        .where(ImplementationActivity.stage_id == stage_id)
        .order_by(ImplementationActivity.display_order)
    ).all()
    tickets = db.scalars(select(Ticket).where(Ticket.stage_id == stage_id)).all()
    tickets_by_activity: dict[int, list[Ticket]] = {}
    for ticket in tickets:
        if ticket.activity_id:
            tickets_by_activity.setdefault(ticket.activity_id, []).append(ticket)
    activity_rows = [{
        "activity": activity,
        "status": activity_status(activity, tickets_by_activity.get(activity.id, [])),
        "progress": activity_progress(activity, tickets_by_activity.get(activity.id, [])),
        "tickets": tickets_by_activity.get(activity.id, []),
    } for activity in activities]
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    return templates.TemplateResponse(
        request,
        "stage_detail.html",
        base_context(
            request,
            db,
            user,
            stage_row=row,
            activity_rows=activity_rows,
            tickets=tickets,
            users=users,
            modules=modules,
        ),
    )


@app.post("/activities/{activity_id}/update")
def activity_update(
    activity_id: int,
    request: Request,
    module_id: str = Form(""),
    responsible_cavaguti_id: str = Form(""),
    responsible_flex_id: str = Form(""),
    due_date: str = Form(""),
    applicable: Optional[str] = Form(None),
    started: Optional[str] = Form(None),
    completed: Optional[str] = Form(None),
    approved: Optional[str] = Form(None),
    notes: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    activity = db.get(ImplementationActivity, activity_id)
    if not activity:
        return RedirectResponse("/methodology", status_code=303)
    activity.module_id = int(module_id) if module_id.isdigit() else None
    activity.responsible_cavaguti_id = int(responsible_cavaguti_id) if responsible_cavaguti_id.isdigit() else None
    activity.responsible_flex_id = int(responsible_flex_id) if responsible_flex_id.isdigit() else None
    activity.due_date = parse_date(due_date)
    activity.applicable = applicable == "on"
    activity.started = started == "on"
    activity.completed = completed == "on"
    activity.approved = approved == "on"
    if activity.approved:
        activity.started = True
        activity.completed = True
    elif activity.completed:
        activity.started = True
    if not activity.applicable:
        activity.started = False
        activity.completed = False
        activity.approved = False
    activity.notes = notes.strip()
    activity.updated_at = datetime.utcnow()
    db.commit()
    return RedirectResponse(f"/stages/{activity.stage_id}#activity-{activity.id}", status_code=303)


@app.get("/tickets", response_class=HTMLResponse)
def tickets_page(
    request: Request,
    status: str = "",
    urgency: str = "",
    waiting_on: str = "",
    module_id: int = 0,
    q: str = "",
    db: Session = Depends(get_db),
):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    project = first_project(db)
    tickets = db.scalars(
        select(Ticket).where(Ticket.project_id == project.id).order_by(Ticket.updated_at.desc(), Ticket.id.desc())
    ).all()
    filtered = []
    for ticket in tickets:
        if status and ticket.status != status:
            continue
        if urgency and ticket.urgency != urgency:
            continue
        if waiting_on and ticket.waiting_on != waiting_on:
            continue
        if module_id and ticket.module_id != module_id:
            continue
        if q and q.lower() not in " ".join([
            ticket.ticket_number,
            ticket.title,
            ticket.description,
            ticket.category,
            ticket.service,
            ticket.tags,
        ]).lower():
            continue
        idle_days = max(0, (date.today() - (ticket.updated_at.date() if ticket.updated_at else date.today())).days)
        filtered.append({"ticket": ticket, "idle_days": idle_days})
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    stages = db.scalars(
        select(ImplementationStage).where(ImplementationStage.project_id == project.id).order_by(ImplementationStage.stage_number)
    ).all()
    activities = db.scalars(
        select(ImplementationActivity).where(ImplementationActivity.project_id == project.id).order_by(ImplementationActivity.display_order)
    ).all()
    metrics = {
        "total": len(tickets),
        "open": sum(1 for ticket in tickets if ticket.status in OPEN_TICKET_STATUSES),
        "resolved": sum(1 for ticket in tickets if ticket.status in DONE_TICKET_STATUSES),
        "blocking": sum(1 for ticket in tickets if ticket.blocks_go_live and ticket.status in OPEN_TICKET_STATUSES),
        "waiting_flex": sum(1 for ticket in tickets if ticket.status in OPEN_TICKET_STATUSES and ticket.waiting_on == "FLEX_SMART"),
        "waiting_cavaguti": sum(1 for ticket in tickets if ticket.status in OPEN_TICKET_STATUSES and ticket.waiting_on == "CAVAGUTI"),
    }
    return templates.TemplateResponse(
        request,
        "tickets.html",
        base_context(
            request,
            db,
            user,
            ticket_rows=filtered,
            metrics=metrics,
            modules=modules,
            stages=stages,
            activities=activities,
            selected_status=status,
            selected_urgency=urgency,
            selected_waiting=waiting_on,
            selected_module=module_id,
            search=q,
            import_message=request.query_params.get("message", ""),
        ),
    )


@app.post("/tickets/add")
def ticket_add(
    request: Request,
    ticket_number: str = Form(...),
    title: str = Form(...),
    description: str = Form(""),
    status: str = Form("ABERTO"),
    urgency: str = Form("MEDIA"),
    category: str = Form(""),
    service: str = Form(""),
    requester: str = Form("Cavaguti"),
    movidesk_owner: str = Form(""),
    waiting_on: str = Form("FLEX_SMART"),
    opened_at: str = Form(""),
    due_date: str = Form(""),
    module_id: str = Form(""),
    stage_id: str = Form(""),
    activity_id: str = Form(""),
    ticket_url: str = Form(""),
    tags: str = Form(""),
    internal_notes: str = Form(""),
    justification: str = Form(""),
    blocks_go_live: Optional[str] = Form(None),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    project = first_project(db)
    number = ticket_number.strip()
    existing = db.scalar(select(Ticket).where(Ticket.project_id == project.id, Ticket.ticket_number == number))
    if existing:
        return RedirectResponse(f"/tickets/{existing.id}", status_code=303)
    activity = db.get(ImplementationActivity, int(activity_id)) if activity_id.isdigit() else None
    stage_obj = db.get(ImplementationStage, int(stage_id)) if stage_id.isdigit() else (activity.stage if activity else None)
    module = db.get(Module, int(module_id)) if module_id.isdigit() else (activity.module if activity else None)
    if not module:
        module = infer_module(db, project.id, title, description, category, service, tags)
    ticket = Ticket(
        project_id=project.id,
        module_id=module.id if module else None,
        stage_id=stage_obj.id if stage_obj else None,
        activity_id=activity.id if activity else None,
        ticket_number=number,
        title=title.strip(),
        description=description.strip(),
        status=status,
        urgency=urgency,
        category=category.strip(),
        service=service.strip(),
        requester=requester.strip(),
        movidesk_owner=movidesk_owner.strip(),
        waiting_on=waiting_on,
        opened_at=parse_datetime_value(opened_at),
        updated_at=parse_datetime_value(opened_at) or datetime.utcnow(),
        due_date=parse_date(due_date),
        blocks_go_live=blocks_go_live == "on",
        ticket_url=ticket_url.strip() or f"https://flexsmart.movidesk.com/Ticket/Edit/{number}",
        tags=tags.strip(),
        internal_notes=internal_notes.strip(),
        justification=justification.strip(),
        created_by_id=user.id,
    )
    db.add(ticket)
    db.commit()
    db.refresh(ticket)
    return RedirectResponse(f"/tickets/{ticket.id}", status_code=303)


@app.post("/tickets/import")
async def tickets_import(
    request: Request,
    file: UploadFile = File(...),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    from urllib.parse import quote_plus
    if not file.filename or not file.filename.lower().endswith((".xlsx", ".csv")):
        return RedirectResponse("/tickets?message=Envie+um+arquivo+XLSX+ou+CSV+válido.", status_code=303)
    try:
        project = first_project(db)
        result = import_tickets_file(db, project.id, await file.read(), file.filename, user.id)
        log_event(
            db, action="MOVIDESK_IMPORT", entity_type="ImportJob",
            entity_id=result.get("import_job_id"),
            description=(
                f'{result["tickets_created"]} ticket(s) criado(s), '
                f'{result["tickets_updated"]} atualizado(s), '
                f'{result["movements_created"]} ação(ões) nova(s)'
            ),
            user=user, request=request, project_id=project.id,
        )
        db.commit()
        message = (
            f'{result["tickets_created"]} ticket(s) criado(s), '
            f'{result["tickets_updated"]} atualizado(s), '
            f'{result["tickets_unchanged"]} sem alteração, '
            f'{result["movements_created"]} nova(s) ação(ões), '
            f'{result["movements_ignored"]} ação(ões) já existente(s) ignorada(s) e '
            f'{result["rows_skipped"]} linha(s) ignorada(s).'
        )
    except Exception as exc:
        message = f"Falha na importação: {exc}"
    return RedirectResponse(f"/tickets?message={quote_plus(message)}", status_code=303)


@app.get("/tickets/template.xlsx")
def tickets_template(request: Request, db: Session = Depends(get_db)):
    if not get_current_user(request, db):
        return RedirectResponse("/login", status_code=303)
    return _xlsx_response(ticket_template_xlsx(), "modelo_importacao_tickets.xlsx")


@app.get("/tickets/export.xlsx")
def tickets_export(request: Request, db: Session = Depends(get_db)):
    if not get_current_user(request, db):
        return RedirectResponse("/login", status_code=303)
    project = first_project(db)
    return _xlsx_response(tickets_export_xlsx(db, project), "tickets_implantacao.xlsx")


@app.get("/tickets/export.csv")
def tickets_export_csv_route(request: Request, db: Session = Depends(get_db)):
    if not get_current_user(request, db):
        return RedirectResponse("/login", status_code=303)
    project = first_project(db)
    return Response(
        content=tickets_export_csv(db, project),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="tickets_implantacao.csv"'},
    )


@app.get("/export/implantacao.xlsx")
def export_full_xlsx(request: Request, db: Session = Depends(get_db)):
    if not get_current_user(request, db):
        return RedirectResponse("/login", status_code=303)
    project = first_project(db)
    return _xlsx_response(full_report_xlsx(db, project), "relatorio_completo_implantacao.xlsx")


@app.get("/tickets/{ticket_id}", response_class=HTMLResponse)
def ticket_detail(ticket_id: int, request: Request, db: Session = Depends(get_db)):
    user, redirect = page_user(request, db)
    if redirect:
        return redirect
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        return RedirectResponse("/tickets", status_code=303)
    project = first_project(db)
    movements = db.scalars(
        select(TicketMovement).where(TicketMovement.ticket_id == ticket.id).order_by(TicketMovement.movement_date.desc())
    ).all()
    attachments = db.scalars(
        select(TicketAttachment)
        .where(TicketAttachment.ticket_id == ticket.id)
        .order_by(TicketAttachment.created_at.desc())
    ).all()
    attachments_by_movement: dict[int, list[TicketAttachment]] = {}
    for attachment in attachments:
        if attachment.movement_id:
            attachments_by_movement.setdefault(attachment.movement_id, []).append(attachment)
    interactions = db.scalars(
        select(CRMInteraction)
        .where(CRMInteraction.entity_type == "TICKET", CRMInteraction.entity_id == ticket.id)
        .order_by(CRMInteraction.created_at.desc())
    ).all()
    users = db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    modules = db.scalars(select(Module).where(Module.project_id == project.id).order_by(Module.display_order)).all()
    stages = db.scalars(select(ImplementationStage).where(ImplementationStage.project_id == project.id).order_by(ImplementationStage.stage_number)).all()
    activities = db.scalars(select(ImplementationActivity).where(ImplementationActivity.project_id == project.id).order_by(ImplementationActivity.display_order)).all()
    idle_days = max(0, (date.today() - (ticket.updated_at.date() if ticket.updated_at else date.today())).days)
    age_days = max(0, (date.today() - (ticket.opened_at.date() if ticket.opened_at else ticket.created_at.date())).days)
    return templates.TemplateResponse(
        request,
        "ticket_detail.html",
        base_context(
            request,
            db,
            user,
            ticket=ticket,
            import_message=request.query_params.get("message", ""),
            movements=movements,
            attachments=attachments,
            attachments_by_movement=attachments_by_movement,
            max_attachment_mb=MAX_ATTACHMENT_MB,
            interactions=interactions,
            users=users,
            modules=modules,
            stages=stages,
            activities=activities,
            idle_days=idle_days,
            age_days=age_days,
            now_value=datetime.now().strftime("%Y-%m-%dT%H:%M"),
        ),
    )


@app.post("/tickets/{ticket_id}/update")
def ticket_update(
    ticket_id: int,
    request: Request,
    title: str = Form(...),
    status: str = Form(...),
    urgency: str = Form(...),
    waiting_on: str = Form(...),
    category: str = Form(""),
    service: str = Form(""),
    requester: str = Form(""),
    movidesk_owner: str = Form(""),
    due_date: str = Form(""),
    module_id: str = Form(""),
    stage_id: str = Form(""),
    activity_id: str = Form(""),
    ticket_url: str = Form(""),
    tags: str = Form(""),
    description: str = Form(""),
    internal_notes: str = Form(""),
    justification: str = Form(""),
    blocks_go_live: Optional[str] = Form(None),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        return RedirectResponse("/tickets", status_code=303)
    activity = db.get(ImplementationActivity, int(activity_id)) if activity_id.isdigit() else None
    stage_obj = db.get(ImplementationStage, int(stage_id)) if stage_id.isdigit() else (activity.stage if activity else None)
    module = db.get(Module, int(module_id)) if module_id.isdigit() else (activity.module if activity else None)
    ticket.title = title.strip()
    ticket.status = status
    ticket.urgency = urgency
    ticket.waiting_on = waiting_on
    ticket.category = category.strip()
    ticket.service = service.strip()
    ticket.requester = requester.strip()
    ticket.movidesk_owner = movidesk_owner.strip()
    ticket.due_date = parse_date(due_date)
    ticket.module_id = module.id if module else None
    ticket.stage_id = stage_obj.id if stage_obj else None
    ticket.activity_id = activity.id if activity else None
    ticket.ticket_url = ticket_url.strip()
    ticket.tags = tags.strip()
    ticket.description = description.strip()
    ticket.internal_notes = internal_notes.strip()
    ticket.justification = justification.strip()
    ticket.blocks_go_live = blocks_go_live == "on"
    ticket.updated_at = datetime.utcnow()
    db.commit()
    return RedirectResponse(f"/tickets/{ticket.id}", status_code=303)


@app.post("/tickets/{ticket_id}/movements/add")
def ticket_movement_add(
    ticket_id: int,
    request: Request,
    movement_date: str = Form(...),
    author: str = Form(...),
    organization: str = Form(""),
    movement_type: str = Form("ATUALIZACAO"),
    description: str = Form(...),
    status_after: str = Form(""),
    waiting_on_after: str = Form(""),
    evidence_url: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_editor(user)
    validate_csrf(request, csrf)
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        return RedirectResponse("/tickets", status_code=303)
    movement_dt = parse_datetime_value(movement_date) or datetime.utcnow()
    db.add(TicketMovement(
        ticket_id=ticket.id,
        movement_date=movement_dt,
        author=author.strip(),
        organization=organization.strip(),
        movement_type=movement_type,
        description=description.strip(),
        status_after=status_after,
        waiting_on_after=waiting_on_after,
        evidence_url=evidence_url.strip(),
        created_by_id=user.id,
        source_origin="MANUAL",
    ))
    ticket.updated_at = max(ticket.updated_at or movement_dt, movement_dt)
    if status_after:
        ticket.status = status_after
    if waiting_on_after:
        ticket.waiting_on = waiting_on_after
    db.commit()
    return RedirectResponse(f"/tickets/{ticket.id}", status_code=303)



@app.post("/tickets/{ticket_id}/attachments/add")
def ticket_attachment_add(
    ticket_id: int,
    request: Request,
    files: list[UploadFile] = File(...),
    description: str = Form(""),
    movement_id: str = Form(""),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_interaction_user(user)
    validate_csrf(request, csrf)
    ticket = db.get(Ticket, ticket_id)
    if not ticket:
        return RedirectResponse("/tickets", status_code=303)

    linked_movement = None
    if movement_id.isdigit():
        linked_movement = db.get(TicketMovement, int(movement_id))
        if not linked_movement or linked_movement.ticket_id != ticket.id:
            linked_movement = None

    stored: list[TicketAttachment] = []
    saved_paths: list[Path] = []
    try:
        for upload in files:
            if not upload.filename:
                continue
            metadata = _store_ticket_upload(ticket.id, upload)
            saved_paths.append(ATTACHMENTS_DIR / str(metadata["relative_path"]))
            attachment = TicketAttachment(
                ticket_id=ticket.id,
                movement_id=linked_movement.id if linked_movement else None,
                description=description.strip(),
                uploaded_by_id=user.id,
                **metadata,
            )
            db.add(attachment)
            stored.append(attachment)
        if not stored:
            raise ValueError("Nenhum arquivo válido foi selecionado.")
        db.flush()
        log_event(
            db,
            action="ANEXO_TICKET_INCLUIDO",
            entity_type="TICKET",
            entity_id=ticket.id,
            description=f"{len(stored)} arquivo(s) anexado(s) ao ticket {ticket.ticket_number}.",
            user=user,
            request=request,
            project_id=ticket.project_id,
            after={"attachments": [item.original_name for item in stored]},
        )
        db.commit()
        message = quote_plus(f"{len(stored)} arquivo(s) anexado(s) com sucesso.")
        return RedirectResponse(f"/tickets/{ticket.id}?message={message}", status_code=303)
    except ValueError as exc:
        db.rollback()
        for saved_path in saved_paths:
            saved_path.unlink(missing_ok=True)
        message = quote_plus(f"Falha no anexo: {exc}")
        return RedirectResponse(f"/tickets/{ticket.id}?message={message}", status_code=303)


@app.get("/tickets/{ticket_id}/attachments/{attachment_id}/download")
def ticket_attachment_download(
    ticket_id: int,
    attachment_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    attachment = db.get(TicketAttachment, attachment_id)
    if not attachment or attachment.ticket_id != ticket_id:
        return RedirectResponse(f"/tickets/{ticket_id}", status_code=303)
    target = (ATTACHMENTS_DIR / attachment.relative_path).resolve()
    if ATTACHMENTS_DIR != target.parent and ATTACHMENTS_DIR not in target.parents:
        return Response("Caminho de anexo inválido.", status_code=400)
    if not target.exists():
        return Response("O arquivo físico não foi localizado no servidor.", status_code=404)
    log_event(
        db,
        action="ANEXO_TICKET_BAIXADO",
        entity_type="TICKET_ATTACHMENT",
        entity_id=attachment.id,
        description=f"Download do arquivo {attachment.original_name}.",
        user=user,
        request=request,
        project_id=attachment.ticket.project_id,
        commit=True,
    )
    return FileResponse(
        target,
        media_type="application/octet-stream",
        filename=attachment.original_name,
        content_disposition_type="attachment",
    )


# Rotas complementares: administração, central de dados, CRM e operação de tarefas.
from .admin_routes import router as admin_router
from .data_routes import router as data_router
from .crm_routes import router as crm_router
from .governance_routes import router as governance_router
from .implementation_routes import router as implementation_router

app.include_router(admin_router)
app.include_router(data_router)
app.include_router(crm_router)
app.include_router(governance_router)
app.include_router(implementation_router)

