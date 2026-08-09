from __future__ import annotations

import json
from datetime import date, datetime
from typing import Any, Optional

from fastapi import Request
from sqlalchemy import inspect
from sqlalchemy.orm import Session

from .models import AuditLog, User


def _json_default(value: Any):
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value)


def model_snapshot(obj: Any) -> dict[str, Any]:
    if obj is None:
        return {}
    try:
        mapper = inspect(obj).mapper
        return {column.key: getattr(obj, column.key) for column in mapper.columns}
    except Exception:
        return {}


def request_ip(request: Optional[Request]) -> str:
    if not request:
        return ""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "")


def log_event(
    db: Session,
    *,
    action: str,
    entity_type: str = "",
    entity_id: Optional[int] = None,
    description: str = "",
    user: Optional[User] = None,
    request: Optional[Request] = None,
    project_id: Optional[int] = None,
    before: Any = None,
    after: Any = None,
    commit: bool = False,
) -> AuditLog:
    before_data = model_snapshot(before) if before is not None and not isinstance(before, dict) else (before or {})
    after_data = model_snapshot(after) if after is not None and not isinstance(after, dict) else (after or {})
    row = AuditLog(
        project_id=project_id,
        user_id=user.id if user else None,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        description=description,
        before_json=json.dumps(before_data, ensure_ascii=False, default=_json_default),
        after_json=json.dumps(after_data, ensure_ascii=False, default=_json_default),
        ip_address=request_ip(request),
        user_agent=(request.headers.get("user-agent", "")[:500] if request else ""),
    )
    db.add(row)
    if commit:
        db.commit()
    return row
