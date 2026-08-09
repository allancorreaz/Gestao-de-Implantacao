from __future__ import annotations

import json
from contextvars import ContextVar
from datetime import date, datetime
from typing import Any, Optional

from sqlalchemy import event, inspect
from sqlalchemy.orm import Session

from .models import AuditLog, DatabaseChangeAudit, ImportJob

_ctx_user_id: ContextVar[Optional[int]] = ContextVar("audit_user_id", default=None)
_ctx_ip: ContextVar[str] = ContextVar("audit_ip", default="")
_ctx_agent: ContextVar[str] = ContextVar("audit_agent", default="")

SENSITIVE = {"password_hash"}
EXCLUDED = (AuditLog, DatabaseChangeAudit, ImportJob)


def set_audit_context(user_id: Optional[int], ip: str = "", user_agent: str = "") -> None:
    _ctx_user_id.set(user_id)
    _ctx_ip.set(ip[:80])
    _ctx_agent.set(user_agent[:500])


def _safe(value: Any):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return value


def _snapshot(obj: Any) -> dict[str, Any]:
    state = inspect(obj)
    data = {}
    for column in state.mapper.columns:
        if column.key in SENSITIVE:
            continue
        try:
            data[column.key] = _safe(getattr(obj, column.key))
        except Exception:
            pass
    return data


def _project_id(obj: Any) -> Optional[int]:
    value = getattr(obj, "project_id", None)
    if value:
        return int(value)
    if obj.__class__.__name__ == "Project":
        return getattr(obj, "id", None)
    return None


@event.listens_for(Session, "before_flush")
def collect_changes(session: Session, _flush_context, _instances):
    if session.info.get("collecting_audit"):
        return
    changes: list[dict[str, Any]] = []
    for obj in session.new:
        if isinstance(obj, EXCLUDED):
            continue
        changes.append({"action": "CREATE", "obj": obj, "before": {}, "after": None})
    for obj in session.dirty:
        if isinstance(obj, EXCLUDED) or not session.is_modified(obj, include_collections=False):
            continue
        state = inspect(obj)
        before = {}
        after = {}
        for attr in state.mapper.column_attrs:
            if attr.key in SENSITIVE:
                continue
            history = state.attrs[attr.key].history
            if history.has_changes():
                before[attr.key] = _safe(history.deleted[0] if history.deleted else None)
                after[attr.key] = _safe(history.added[0] if history.added else getattr(obj, attr.key, None))
        if before or after:
            changes.append({"action": "UPDATE", "obj": obj, "before": before, "after": after})
    for obj in session.deleted:
        if isinstance(obj, EXCLUDED):
            continue
        changes.append({"action": "DELETE", "obj": obj, "before": _snapshot(obj), "after": {}})
    if changes:
        session.info.setdefault("pending_audit_changes", []).extend(changes)


@event.listens_for(Session, "after_flush_postexec")
def write_changes(session: Session, _flush_context):
    changes = session.info.pop("pending_audit_changes", [])
    if not changes:
        return
    session.info["collecting_audit"] = True
    try:
        for item in changes:
            obj = item["obj"]
            after = _snapshot(obj) if item["after"] is None else item["after"]
            entity_id = getattr(obj, "id", None)
            session.add(AuditLog(
                project_id=_project_id(obj),
                user_id=_ctx_user_id.get(),
                action=item["action"],
                entity_type=obj.__class__.__name__,
                entity_id=entity_id,
                description=f"{item['action']} automático via aplicação",
                before_json=json.dumps(item["before"], ensure_ascii=False, default=str),
                after_json=json.dumps(after, ensure_ascii=False, default=str),
                ip_address=_ctx_ip.get(),
                user_agent=_ctx_agent.get(),
            ))
    finally:
        session.info["collecting_audit"] = False
