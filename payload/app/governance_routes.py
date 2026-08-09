from __future__ import annotations

from datetime import date, datetime, timedelta
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .auth import ensure_admin, ensure_csrf, get_current_user, is_admin, validate_csrf
from .database import BASE_DIR, get_db, database_backend
from .metrics import project_progress
from .models import (
    ActivityApproval, ActivityCompletionCriterion, DataComparison, DecisionRecord,
    FriendlyHistory, GoLivePlanItem, ImplementationActivity, ImplementationMeeting,
    ImplementationRisk, MeetingGeneratedRecord, PendingItem, Project, Task, Ticket,
    User, WeeklyExecutiveSnapshot,
)

router = APIRouter()
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

def _fmt_date(value):
    if not value: return "—"
    if isinstance(value, datetime): return value.strftime("%d/%m/%Y %H:%M")
    return value.strftime("%d/%m/%Y")

templates.env.filters["fmt_date"] = _fmt_date


def _project(db: Session) -> Project:
    return db.scalar(select(Project).order_by(Project.id).limit(1))


def _ctx(request: Request, db: Session, user: User, **extra):
    project = _project(db)
    return {
        "request": request, "user": user, "editable": is_admin(user), "is_admin": is_admin(user),
        "can_operate_tasks": user.role in {"ADMIN", "PADRAO"},
        "can_add_interactions": user.role in {"ADMIN", "PADRAO"},
        "database_backend": database_backend(), "csrf_token": ensure_csrf(request),
        "project": project, "project_progress": project_progress(db, project.id), **extra,
    }


def _require(request: Request, db: Session):
    user = get_current_user(request, db)
    if not user:
        return None, RedirectResponse("/login", status_code=303)
    return user, None


def _history(db: Session, project_id: int, user: User, entity_type: str, entity_id: int | None,
             action: str, summary: str, details: str = ""):
    db.add(FriendlyHistory(project_id=project_id, user_id=user.id, entity_type=entity_type,
                           entity_id=entity_id, action=action, summary=summary, details=details))


def evidence_metrics(db: Session, project_id: int) -> dict:
    activities = list(db.scalars(select(ImplementationActivity).where(
        ImplementationActivity.project_id == project_id,
        ImplementationActivity.applicable == True,
    )))
    if not activities:
        return {"progress": 0.0, "confidence": 0.0, "total": 0, "approved": 0,
                "waiting": 0, "without_owner": 0, "without_due": 0}
    ids = [a.id for a in activities]
    criteria = list(db.scalars(select(ActivityCompletionCriterion).where(
        ActivityCompletionCriterion.activity_id.in_(ids))))
    approvals = list(db.scalars(select(ActivityApproval).where(ActivityApproval.activity_id.in_(ids))))
    by_criteria: dict[int, list] = {}
    by_approval: dict[int, dict[str, ActivityApproval]] = {}
    for c in criteria: by_criteria.setdefault(c.activity_id, []).append(c)
    for a in approvals: by_approval.setdefault(a.activity_id, {})[a.level] = a

    progress_points, confidence_points = [], []
    approved = waiting = without_owner = without_due = 0
    for activity in activities:
        cs = by_criteria.get(activity.id, [])
        required = [c for c in cs if c.required]
        criteria_ok = bool(required) and all(c.completed for c in required)
        aps = by_approval.get(activity.id, {})
        op_ok = aps.get("OPERACIONAL") and aps["OPERACIONAL"].status == "APROVADO"
        mg_ok = aps.get("GERENCIAL") and aps["GERENCIAL"].status == "APROVADO"
        if criteria_ok and op_ok and mg_ok:
            points = 100; approved += 1
        elif activity.completed or criteria_ok:
            points = 90; waiting += 1
        elif activity.started or cs:
            points = 50
        else:
            points = 0
        progress_points.append(points)

        dimensions = [
            bool(activity.responsible_cavaguti_id or activity.responsible_flex_id),
            bool(activity.due_date), bool(required), bool(cs and any(c.evidence for c in cs)),
            bool(op_ok), bool(mg_ok), bool(activity.updated_at and activity.updated_at >= datetime.utcnow()-timedelta(days=14)),
        ]
        confidence_points.append(sum(dimensions) / len(dimensions) * 100)
        if not dimensions[0]: without_owner += 1
        if not dimensions[1]: without_due += 1
    return {
        "progress": round(sum(progress_points)/len(progress_points), 1),
        "confidence": round(sum(confidence_points)/len(confidence_points), 1),
        "total": len(activities), "approved": approved, "waiting": waiting,
        "without_owner": without_owner, "without_due": without_due,
    }


def aging_metrics(db: Session, project_id: int) -> dict:
    now = datetime.utcnow(); today = date.today()
    tickets = list(db.scalars(select(Ticket).where(Ticket.project_id == project_id,
        Ticket.status.notin_(["RESOLVIDO", "FECHADO", "CANCELADO"]))))
    tasks = list(db.scalars(select(Task).where(Task.project_id == project_id,
        Task.status.notin_(["CONCLUIDA", "CANCELADA"]))))
    stale = []
    buckets = {"0_3": 0, "4_7": 0, "8_15": 0, "16_plus": 0}
    for t in tickets:
        days = max(0, (now - (t.updated_at or t.created_at)).days)
        key = "0_3" if days <= 3 else "4_7" if days <= 7 else "8_15" if days <= 15 else "16_plus"
        buckets[key] += 1
        if days >= 8: stale.append((t, days))
    overdue = [t for t in tasks if t.due_date and t.due_date < today]
    return {"buckets": buckets, "stale_tickets": sorted(stale, key=lambda x: x[1], reverse=True),
            "overdue_tasks": overdue}


def create_snapshot(db: Session, project_id: int, notes: str = "") -> WeeklyExecutiveSnapshot:
    em = evidence_metrics(db, project_id); age = aging_metrics(db, project_id)
    blockers = db.scalar(select(func.count()).select_from(PendingItem).where(
        PendingItem.project_id == project_id, PendingItem.blocks_go_live == True,
        PendingItem.status.notin_(["CONCLUIDA", "RESOLVIDA", "CANCELADA"]))) or 0
    critical = db.scalar(select(func.count()).select_from(ImplementationRisk).where(
        ImplementationRisk.project_id == project_id, ImplementationRisk.score >= 9,
        ImplementationRisk.status.notin_(["ENCERRADO", "MITIGADO"]))) or 0
    total_go = db.scalar(select(func.count()).select_from(GoLivePlanItem).where(GoLivePlanItem.project_id == project_id)) or 0
    done_go = db.scalar(select(func.count()).select_from(GoLivePlanItem).where(
        GoLivePlanItem.project_id == project_id, GoLivePlanItem.status == "CONCLUIDO")) or 0
    readiness = round(done_go/total_go*100, 1) if total_go else 0
    ref = date.today()
    snap = db.scalar(select(WeeklyExecutiveSnapshot).where(
        WeeklyExecutiveSnapshot.project_id == project_id,
        WeeklyExecutiveSnapshot.reference_date == ref))
    if not snap:
        snap = WeeklyExecutiveSnapshot(project_id=project_id, reference_date=ref)
        db.add(snap)
    snap.progress_percent = em["progress"]; snap.confidence_percent = em["confidence"]
    snap.open_blockers = blockers; snap.critical_risks = critical
    snap.overdue_tasks = len(age["overdue_tasks"]); snap.stale_tickets = len(age["stale_tickets"])
    snap.go_live_readiness = readiness; snap.notes = notes
    return snap


@router.get("/governance", response_class=HTMLResponse)
def governance_home(request: Request, db: Session = Depends(get_db)):
    user, redirect = _require(request, db)
    if redirect: return redirect
    project = _project(db); em = evidence_metrics(db, project.id); age = aging_metrics(db, project.id)
    risks = list(db.scalars(select(ImplementationRisk).where(ImplementationRisk.project_id == project.id).order_by(ImplementationRisk.score.desc()).limit(8)))
    snapshots = list(db.scalars(select(WeeklyExecutiveSnapshot).where(WeeklyExecutiveSnapshot.project_id == project.id).order_by(WeeklyExecutiveSnapshot.reference_date.desc()).limit(12)))
    blockers = list(db.scalars(select(PendingItem).where(PendingItem.project_id == project.id, PendingItem.blocks_go_live == True, PendingItem.status.notin_(["CONCLUIDA","RESOLVIDA","CANCELADA"]))))
    escalations = []
    for ticket, days in age["stale_tickets"]:
        escalations.append({"type":"Ticket", "reference":f"#{ticket.ticket_number}", "title":ticket.title,
                            "days":days, "impact":"Pode atrasar validações e a virada." if ticket.blocks_go_live else "Atendimento sem atualização recente.",
                            "solution":"Solicitar prazo formal à Flex Smart e registrar responsável pela próxima ação."})
    for task in age["overdue_tasks"]:
        escalations.append({"type":"Tarefa", "reference":f"T-{task.id}", "title":task.title,
                            "days":(date.today()-task.due_date).days, "impact":"Prazo planejado ultrapassado.",
                            "solution":"Replanejar prazo, confirmar responsável e remover impedimentos."})
    return templates.TemplateResponse(request, "governance.html", _ctx(request, db, user,
        evidence=em, aging=age, risks=risks, snapshots=snapshots, blockers=blockers,
        escalations=sorted(escalations, key=lambda x:x["days"], reverse=True)[:12]))


@router.get("/governance/criteria", response_class=HTMLResponse)
def criteria_page(request: Request, activity_id: int | None = None, db: Session = Depends(get_db)):
    user, redirect = _require(request, db)
    if redirect: return redirect
    project = _project(db)
    activities = list(db.scalars(select(ImplementationActivity).where(ImplementationActivity.project_id == project.id).order_by(ImplementationActivity.display_order)))
    selected = db.get(ImplementationActivity, activity_id) if activity_id else (activities[0] if activities else None)
    criteria = list(db.scalars(select(ActivityCompletionCriterion).where(ActivityCompletionCriterion.activity_id == selected.id))) if selected else []
    approvals = list(db.scalars(select(ActivityApproval).where(ActivityApproval.activity_id == selected.id))) if selected else []
    users = list(db.scalars(select(User).where(User.active == True).order_by(User.full_name)))
    return templates.TemplateResponse(request, "governance_criteria.html", _ctx(request, db, user,
        activities=activities, selected=selected, criteria=criteria, approvals=approvals, users=users))


@router.post("/governance/criteria/add")
def criterion_add(request: Request, activity_id: int = Form(...), title: str = Form(...),
                  description: str = Form(""), required: str | None = Form(None), csrf: str = Form(..., alias="_csrf"), db: Session = Depends(get_db)):
    user, redirect = _require(request, db)
    if redirect: return redirect
    validate_csrf(request, csrf); ensure_admin(user)
    c = ActivityCompletionCriterion(activity_id=activity_id, title=title.strip(), description=description.strip(), required=bool(required))
    db.add(c); db.flush(); activity = db.get(ImplementationActivity, activity_id)
    _history(db, activity.project_id, user, "CRITERIO", c.id, "CRIADO", f"Critério criado: {c.title}")
    db.commit(); return RedirectResponse(f"/governance/criteria?activity_id={activity_id}", status_code=303)


@router.post("/governance/criteria/{criterion_id}/toggle")
def criterion_toggle(criterion_id: int, request: Request, evidence: str = Form(""), csrf: str = Form(..., alias="_csrf"), db: Session = Depends(get_db)):
    user, redirect = _require(request, db)
    if redirect: return redirect
    validate_csrf(request, csrf)
    if user.role not in {"ADMIN","PADRAO"}: return RedirectResponse("/governance", status_code=303)
    c = db.get(ActivityCompletionCriterion, criterion_id); activity = db.get(ImplementationActivity, c.activity_id)
    c.completed = not c.completed; c.evidence = evidence.strip() or c.evidence
    c.completed_by_id = user.id if c.completed else None; c.completed_at = datetime.utcnow() if c.completed else None
    _history(db, activity.project_id, user, "CRITERIO", c.id, "ATUALIZADO", f"Critério {'concluído' if c.completed else 'reaberto'}: {c.title}", c.evidence)
    db.commit(); return RedirectResponse(f"/governance/criteria?activity_id={activity.id}", status_code=303)


@router.post("/governance/approval")
def approval_save(request: Request, activity_id: int = Form(...), level: str = Form(...), status: str = Form(...),
                  notes: str = Form(""), evidence: str = Form(""), csrf: str = Form(..., alias="_csrf"), db: Session = Depends(get_db)):
    user, redirect = _require(request, db)
    if redirect: return redirect
    validate_csrf(request, csrf)
    if user.role not in {"ADMIN","PADRAO"}: return RedirectResponse("/governance", status_code=303)
    level = level.upper()
    a = db.scalar(select(ActivityApproval).where(ActivityApproval.activity_id == activity_id, ActivityApproval.level == level))
    if not a: a = ActivityApproval(activity_id=activity_id, level=level); db.add(a)
    a.status=status; a.notes=notes.strip(); a.evidence=evidence.strip(); a.approver_id=user.id
    a.approved_at=datetime.utcnow() if status=="APROVADO" else None
    activity=db.get(ImplementationActivity, activity_id)
    _history(db, activity.project_id, user, "APROVACAO", a.id, status, f"Aprovação {level.lower()} da atividade {activity.title}: {status}", notes)
    db.commit(); return RedirectResponse(f"/governance/criteria?activity_id={activity_id}", status_code=303)


@router.get("/governance/go-live", response_class=HTMLResponse)
def go_live_page(request: Request, db: Session = Depends(get_db)):
    user, redirect = _require(request, db)
    if redirect:return redirect
    project=_project(db); items=list(db.scalars(select(GoLivePlanItem).where(GoLivePlanItem.project_id==project.id).order_by(GoLivePlanItem.planned_at, GoLivePlanItem.id)))
    users=list(db.scalars(select(User).where(User.active == True).order_by(User.full_name)))
    return templates.TemplateResponse(request,"go_live.html",_ctx(request,db,user,items=items,users=users))


@router.post("/governance/go-live/add")
def go_live_add(request:Request,title:str=Form(...),description:str=Form(""),phase:str=Form(...),owner_id:int|None=Form(None),planned_at:str=Form(""),critical:str|None=Form(None),blocks_go_live:str|None=Form(None),rollback_action:str=Form(""),csrf:str=Form(..., alias="_csrf"),db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    validate_csrf(request,csrf);ensure_admin(user);project=_project(db)
    dt=datetime.fromisoformat(planned_at) if planned_at else None
    item=GoLivePlanItem(project_id=project.id,title=title.strip(),description=description.strip(),phase=phase,owner_id=owner_id or None,planned_at=dt,critical=bool(critical),blocks_go_live=bool(blocks_go_live),rollback_action=rollback_action.strip())
    db.add(item);db.flush();_history(db,project.id,user,"PLANO_VIRADA",item.id,"CRIADO",f"Item do plano de virada criado: {item.title}");db.commit()
    return RedirectResponse("/governance/go-live",303)


@router.post("/governance/go-live/{item_id}/status")
def go_live_status(item_id:int,request:Request,status:str=Form(...),evidence:str=Form(""),csrf:str=Form(..., alias="_csrf"),db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    validate_csrf(request,csrf)
    if user.role not in {"ADMIN","PADRAO"}:return RedirectResponse("/governance/go-live",303)
    item=db.get(GoLivePlanItem,item_id);item.status=status;item.evidence=evidence.strip() or item.evidence;item.completed_at=datetime.utcnow() if status=="CONCLUIDO" else None
    _history(db,item.project_id,user,"PLANO_VIRADA",item.id,"STATUS",f"{item.title}: {status}",evidence);db.commit();return RedirectResponse("/governance/go-live",303)


@router.get("/governance/meetings", response_class=HTMLResponse)
def meetings_page(request:Request,db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    project=_project(db);meetings=list(db.scalars(select(ImplementationMeeting).where(ImplementationMeeting.project_id==project.id).order_by(ImplementationMeeting.meeting_at.desc())))
    generated=list(db.scalars(select(MeetingGeneratedRecord).order_by(MeetingGeneratedRecord.created_at.desc()).limit(100)))
    users=list(db.scalars(select(User).where(User.active == True).order_by(User.full_name)))
    return templates.TemplateResponse(request,"meetings.html",_ctx(request,db,user,meetings=meetings,generated=generated,users=users))


@router.post("/governance/meetings/add")
def meeting_add(request:Request,title:str=Form(...),meeting_at:str=Form(""),participants:str=Form(""),agenda:str=Form(""),minutes:str=Form(""),csrf:str=Form(..., alias="_csrf"),db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    validate_csrf(request,csrf);ensure_admin(user);project=_project(db)
    meeting=ImplementationMeeting(project_id=project.id,title=title.strip(),meeting_at=datetime.fromisoformat(meeting_at) if meeting_at else datetime.utcnow(),participants=participants.strip(),agenda=agenda.strip(),minutes=minutes.strip(),created_by_id=user.id)
    db.add(meeting);db.flush();_history(db,project.id,user,"REUNIAO",meeting.id,"CRIADA",f"Reunião registrada: {meeting.title}");db.commit();return RedirectResponse("/governance/meetings",303)


@router.post("/governance/meetings/{meeting_id}/generate")
def meeting_generate(meeting_id:int,request:Request,record_type:str=Form(...),title:str=Form(...),description:str=Form(""),responsible_id:int|None=Form(None),due_date:str=Form(""),csrf:str=Form(..., alias="_csrf"),db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    validate_csrf(request,csrf);ensure_admin(user);meeting=db.get(ImplementationMeeting,meeting_id);project_id=meeting.project_id
    due=date.fromisoformat(due_date) if due_date else None;entity_id=None;rt=record_type.upper()
    if rt=="TAREFA":
        obj=Task(project_id=project_id,title=title.strip(),description=description.strip(),responsible_id=responsible_id or None,due_date=due,created_by_id=user.id);db.add(obj);db.flush();entity_id=obj.id
    elif rt=="PENDENCIA":
        obj=PendingItem(project_id=project_id,title=title.strip(),description=description.strip(),responsible_id=responsible_id or None,due_date=due);db.add(obj);db.flush();entity_id=obj.id
    else:
        obj=DecisionRecord(project_id=project_id,title=title.strip(),decision=description.strip() or title.strip(),decided_by_id=user.id,decision_date=date.today());db.add(obj);db.flush();entity_id=obj.id;rt="DECISAO"
    rec=MeetingGeneratedRecord(meeting_id=meeting.id,record_type=rt,title=title.strip(),description=description.strip(),responsible_id=responsible_id or None,due_date=due,generated_entity_id=entity_id);db.add(rec)
    _history(db,project_id,user,"REUNIAO",meeting.id,"GEROU_REGISTRO",f"Reunião gerou {rt.lower()}: {title.strip()}");db.commit();return RedirectResponse("/governance/meetings",303)


@router.get("/governance/comparisons", response_class=HTMLResponse)
def comparisons_page(request:Request,db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    project=_project(db);items=list(db.scalars(select(DataComparison).where(DataComparison.project_id==project.id).order_by(DataComparison.created_at.desc())))
    users=list(db.scalars(select(User).where(User.active == True).order_by(User.full_name)))
    return templates.TemplateResponse(request,"comparisons.html",_ctx(request,db,user,items=items,users=users))


@router.post("/governance/comparisons/add")
def comparison_add(request:Request,entity_type:str=Form(...),description:str=Form(""),sample_size:int=Form(0),matched_count:int=Form(0),divergent_count:int=Form(0),missing_count:int=Form(0),responsible_id:int|None=Form(None),evidence:str=Form(""),notes:str=Form(""),csrf:str=Form(..., alias="_csrf"),db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    validate_csrf(request,csrf);ensure_admin(user);project=_project(db)
    status="APROVADO" if sample_size>0 and matched_count==sample_size and divergent_count==0 and missing_count==0 else "DIVERGENTE" if divergent_count or missing_count else "PENDENTE"
    item=DataComparison(project_id=project.id,entity_type=entity_type.strip(),description=description.strip(),sample_size=sample_size,matched_count=matched_count,divergent_count=divergent_count,missing_count=missing_count,responsible_id=responsible_id or None,evidence=evidence.strip(),notes=notes.strip(),status=status,validated_at=datetime.utcnow())
    db.add(item);db.flush();_history(db,project.id,user,"COMPARACAO",item.id,"CRIADA",f"Comparação Bimer x Flex Smart: {item.entity_type} ({status})");db.commit();return RedirectResponse("/governance/comparisons",303)


@router.get("/governance/risks",response_class=HTMLResponse)
def risks_page(request:Request,db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    project=_project(db);items=list(db.scalars(select(ImplementationRisk).where(ImplementationRisk.project_id==project.id).order_by(ImplementationRisk.score.desc(),ImplementationRisk.updated_at.desc())))
    users=list(db.scalars(select(User).where(User.active == True).order_by(User.full_name)))
    return templates.TemplateResponse(request,"risks.html",_ctx(request,db,user,items=items,users=users))


@router.post("/governance/risks/add")
def risk_add(request:Request,title:str=Form(...),description:str=Form(""),probability:str=Form(...),impact:str=Form(...),owner_id:int|None=Form(None),preventive_action:str=Form(""),contingency_plan:str=Form(""),due_date:str=Form(""),csrf:str=Form(..., alias="_csrf"),db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    validate_csrf(request,csrf);ensure_admin(user);project=_project(db)
    scale={"BAIXA":1,"MEDIA":2,"ALTA":3,"CRITICA":4};score=scale.get(probability,2)*scale.get(impact,2)
    item=ImplementationRisk(project_id=project.id,title=title.strip(),description=description.strip(),probability=probability,impact=impact,score=score,owner_id=owner_id or None,preventive_action=preventive_action.strip(),contingency_plan=contingency_plan.strip(),due_date=date.fromisoformat(due_date) if due_date else None)
    db.add(item);db.flush();_history(db,project.id,user,"RISCO",item.id,"CRIADO",f"Risco registrado: {item.title} (pontuação {score})");db.commit();return RedirectResponse("/governance/risks",303)


@router.post("/governance/risks/{risk_id}/status")
def risk_status(risk_id:int,request:Request,status:str=Form(...),csrf:str=Form(..., alias="_csrf"),db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    validate_csrf(request,csrf);ensure_admin(user);item=db.get(ImplementationRisk,risk_id);item.status=status
    _history(db,item.project_id,user,"RISCO",item.id,"STATUS",f"Risco {item.title}: {status}");db.commit();return RedirectResponse("/governance/risks",303)


@router.get("/governance/history",response_class=HTMLResponse)
def history_page(request:Request,db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    project=_project(db);items=list(db.scalars(select(FriendlyHistory).where(FriendlyHistory.project_id==project.id).order_by(FriendlyHistory.created_at.desc()).limit(500)))
    users={u.id:u for u in db.scalars(select(User))}
    return templates.TemplateResponse(request,"friendly_history.html",_ctx(request,db,user,items=items,users=users))


@router.post("/governance/snapshots/create")
def snapshot_create(request:Request,notes:str=Form(""),csrf:str=Form(..., alias="_csrf"),db:Session=Depends(get_db)):
    user,redirect=_require(request,db)
    if redirect:return redirect
    validate_csrf(request,csrf);ensure_admin(user);project=_project(db);snap=create_snapshot(db,project.id,notes.strip())
    db.flush();_history(db,project.id,user,"SNAPSHOT",snap.id,"CRIADO",f"Snapshot executivo de {snap.reference_date.strftime('%d/%m/%Y')} criado.");db.commit();return RedirectResponse("/governance",303)


def ensure_weekly_snapshot(db:Session):
    project=_project(db)
    if not project:return
    last=db.scalar(select(WeeklyExecutiveSnapshot).where(WeeklyExecutiveSnapshot.project_id==project.id).order_by(WeeklyExecutiveSnapshot.reference_date.desc()).limit(1))
    if not last or last.reference_date <= date.today()-timedelta(days=7):
        create_snapshot(db,project.id,"Snapshot automático semanal");db.commit()

