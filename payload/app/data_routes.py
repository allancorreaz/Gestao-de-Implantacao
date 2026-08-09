from __future__ import annotations

from urllib.parse import quote_plus

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlalchemy.orm import Session

from .audit import log_event
from .auth import can_export, ensure_admin, get_current_user, is_admin, validate_csrf
from .bulk_io import (
    REGISTRIES,
    count_registry,
    export_registry_csv,
    export_registry_xlsx,
    get_registry,
    import_registry_file,
    template_registry_xlsx,
)
from .database import get_db

router = APIRouter()


def _helpers():
    from .main import base_context, first_project, templates
    return base_context, first_project, templates


def _file_response(content: bytes, filename: str, media_type: str) -> Response:
    safe = filename.replace('"', "")
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{safe}"'},
    )


@router.get("/data", response_class=HTMLResponse)
def data_center_root(request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    if not is_admin(user):
        return RedirectResponse("/?message=Central+de+dados+restrita+aos+administradores", status_code=303)
    return RedirectResponse("/data/import", status_code=303)


def _data_center_page(request: Request, message: str, mode: str, db: Session):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    base_context, first_project, templates = _helpers()
    project = first_project(db)
    registries = [{"spec": spec, "count": count_registry(db, spec, project.id)} for spec in REGISTRIES.values()]
    return templates.TemplateResponse(
        request, "data_center.html",
        base_context(request, db, user, registries=registries, message=message, data_mode=mode),
    )


@router.get("/data/import", response_class=HTMLResponse)
def data_import_center(request: Request, message: str = "", db: Session = Depends(get_db)):
    return _data_center_page(request, message, "import", db)


@router.get("/data/export", response_class=HTMLResponse)
def data_export_center(request: Request, message: str = "", db: Session = Depends(get_db)):
    return _data_center_page(request, message, "export", db)


@router.get("/data/{registry}/template.xlsx")
def data_template(registry: str, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    spec = get_registry(registry)
    if spec.export_only:
        return RedirectResponse("/data?message=Cadastro+somente+para+exportação", status_code=303)
    content = template_registry_xlsx(spec)
    log_event(db, action="DOWNLOAD_TEMPLATE", entity_type=registry, description=f"Modelo XLSX: {spec.label}",
              user=user, request=request, commit=True)
    return _file_response(content, f"modelo_{registry}.xlsx",
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/data/{registry}/export.xlsx")
def data_export_xlsx(registry: str, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    _base_context, first_project, _templates = _helpers()
    project = first_project(db)
    spec = get_registry(registry)
    content = export_registry_xlsx(db, spec, project.id)
    log_event(db, action="EXPORT_XLSX", entity_type=registry, description=f"Exportação XLSX: {spec.label}",
              user=user, request=request, project_id=project.id, commit=True)
    return _file_response(content, f"{registry}.xlsx",
                          "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.get("/data/{registry}/export.csv")
def data_export_csv(registry: str, request: Request, db: Session = Depends(get_db)):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    _base_context, first_project, _templates = _helpers()
    project = first_project(db)
    spec = get_registry(registry)
    content = export_registry_csv(db, spec, project.id)
    log_event(db, action="EXPORT_CSV", entity_type=registry, description=f"Exportação CSV: {spec.label}",
              user=user, request=request, project_id=project.id, commit=True)
    return _file_response(content, f"{registry}.csv", "text/csv; charset=utf-8")


@router.post("/data/{registry}/import")
async def data_import(
    registry: str,
    request: Request,
    file: UploadFile = File(...),
    csrf: str = Form(..., alias="_csrf"),
    db: Session = Depends(get_db),
):
    user = get_current_user(request, db)
    if not user:
        return RedirectResponse("/login", status_code=303)
    ensure_admin(user)
    validate_csrf(request, csrf)
    _base_context, first_project, _templates = _helpers()
    project = first_project(db)
    try:
        spec = get_registry(registry)
        filename = file.filename or "importacao.xlsx"
        if not filename.lower().endswith((".xlsx", ".csv")):
            raise ValueError("Envie um arquivo XLSX ou CSV")
        result = import_registry_file(
            db,
            spec=spec,
            content=await file.read(),
            filename=filename,
            project_id=project.id,
            user=user,
            request=request,
        )
        message = (
            f"{spec.label}: {result['created']} criado(s), {result['updated']} atualizado(s), "
            f"{len(result['errors'])} erro(s)."
        )
        if result["errors"]:
            message += " Consulte Administração > Auditoria para os detalhes."
    except Exception as exc:
        db.rollback()
        message = f"Falha na importação: {exc}"
    return RedirectResponse(f"/data/import?message={quote_plus(message)}", status_code=303)
