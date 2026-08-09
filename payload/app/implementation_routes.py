from __future__ import annotations

from datetime import datetime
from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .audit import log_event
from .auth import ensure_admin, get_current_user, validate_csrf
from .database import get_db
from .models import ImplementationActivity, ImplementationStage, ProjectResource, TrainingRecord, User

router = APIRouter()

def _helpers():
    from .main import base_context, first_project, parse_datetime_value, templates
    return base_context, first_project, parse_datetime_value, templates

@router.get("/planning/trainings", response_class=HTMLResponse)
def trainings_page(request: Request, message: str = "", db: Session = Depends(get_db)):
    user=get_current_user(request,db)
    if not user: return RedirectResponse("/login",status_code=303)
    base_context, first_project, _parse_dt, templates=_helpers(); project=first_project(db)
    trainings=db.scalars(select(TrainingRecord).where(TrainingRecord.project_id==project.id).order_by(TrainingRecord.scheduled_at.desc(),TrainingRecord.id.desc())).all()
    resources=db.scalars(select(ProjectResource).where(ProjectResource.project_id==project.id,ProjectResource.active == True).order_by(ProjectResource.display_order,ProjectResource.id)).all()
    stages=db.scalars(select(ImplementationStage).where(ImplementationStage.project_id==project.id).order_by(ImplementationStage.display_order)).all()
    activities=db.scalars(select(ImplementationActivity).where(ImplementationActivity.project_id==project.id).order_by(ImplementationActivity.display_order)).all()
    users=db.scalars(select(User).where(User.active == True).order_by(User.full_name)).all()
    return templates.TemplateResponse(request,"trainings.html",base_context(request,db,user,trainings=trainings,resources=resources,stages=stages,activities=activities,users=users,message=message))

@router.post("/planning/trainings/add")
def add_training(request:Request,title:str=Form(...),training_type:str=Form("TREINAMENTO"),status:str=Form("PLANEJADO"),scheduled_at:str=Form(""),completed_at:str=Form(""),stage_id:str=Form(""),activity_id:str=Form(""),responsible_id:str=Form(""),participants:str=Form(""),training_url:str=Form(""),recording_url:str=Form(""),material_url:str=Form(""),observations:str=Form(""),csrf:str=Form(...,alias="_csrf"),db:Session=Depends(get_db)):
    user=get_current_user(request,db)
    if not user:return RedirectResponse("/login",status_code=303)
    ensure_admin(user);validate_csrf(request,csrf)
    _base,first_project,parse_dt,_templates=_helpers();project=first_project(db)
    item=TrainingRecord(project_id=project.id,title=title.strip(),training_type=training_type,status=status,scheduled_at=parse_dt(scheduled_at),completed_at=parse_dt(completed_at),stage_id=int(stage_id) if stage_id.isdigit() else None,activity_id=int(activity_id) if activity_id.isdigit() else None,responsible_id=int(responsible_id) if responsible_id.isdigit() else None,participants=participants.strip(),training_url=training_url.strip(),recording_url=recording_url.strip(),material_url=material_url.strip(),observations=observations.strip(),created_by_id=user.id)
    db.add(item);db.flush();log_event(db,action="TREINAMENTO_CRIADO",entity_type="TRAINING",entity_id=item.id,description=item.title,user=user,request=request,project_id=project.id);db.commit()
    return RedirectResponse("/planning/trainings?message="+quote_plus("Treinamento registrado."),status_code=303)

@router.post("/planning/resources/add")
def add_resource(request:Request,title:str=Form(...),resource_type:str=Form("LINK"),url:str=Form(""),description:str=Form(""),visible_to_all:str|None=Form(None),display_order:int=Form(0),csrf:str=Form(...,alias="_csrf"),db:Session=Depends(get_db)):
    user=get_current_user(request,db)
    if not user:return RedirectResponse("/login",status_code=303)
    ensure_admin(user);validate_csrf(request,csrf)
    _base,first_project,_parse_dt,_templates=_helpers();project=first_project(db)
    item=ProjectResource(project_id=project.id,title=title.strip(),resource_type=resource_type,url=url.strip(),description=description.strip(),visible_to_all=visible_to_all=="on",display_order=display_order,created_by_id=user.id)
    db.add(item);db.flush();log_event(db,action="RECURSO_CRIADO",entity_type="PROJECT_RESOURCE",entity_id=item.id,description=item.title,user=user,request=request,project_id=project.id);db.commit()
    return RedirectResponse("/planning/trainings?message="+quote_plus("Recurso registrado."),status_code=303)

