from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    DataValidationRecord,
    DecisionRecord,
    ImportBatch,
    Module,
    PendingItem,
    Task,
    Ticket,
    TicketMovement,
)
from .services import (
    DONE_TICKET_STATUSES,
    DONE_WORK_STATUSES,
    OPEN_TICKET_STATUSES,
    OPEN_WORK_STATUSES,
    module_metrics_bulk,
    project_progress_from_stages,
    stage_metrics_bulk,
)


def module_progress(db: Session, module_id: int) -> int:
    module = db.get(Module, module_id)
    if not module:
        return 0
    for row in module_metrics_bulk(db, module.project_id):
        if row["module"].id == module_id:
            return row["progress"]
    return 0


def module_status(db: Session, module_id: int) -> str:
    module = db.get(Module, module_id)
    if not module:
        return "NAO_INICIADO"
    for row in module_metrics_bulk(db, module.project_id):
        if row["module"].id == module_id:
            return row["status"]
    return "NAO_INICIADO"


def project_progress(db: Session, project_id: int) -> int:
    stages = stage_metrics_bulk(db, project_id)
    if stages:
        return project_progress_from_stages(stages)
    modules = module_metrics_bulk(db, project_id)
    if not modules:
        return 0
    return round(sum(row["progress"] for row in modules) / len(modules))


def dashboard_metrics(db: Session, project_id: int) -> dict[str, Any]:
    stage_rows = stage_metrics_bulk(db, project_id)
    module_rows = module_metrics_bulk(db, project_id)
    tasks = db.scalars(select(Task).where(Task.project_id == project_id)).all()
    pendencies = db.scalars(select(PendingItem).where(PendingItem.project_id == project_id)).all()
    imports = db.scalars(select(ImportBatch).where(ImportBatch.project_id == project_id)).all()
    tickets = db.scalars(select(Ticket).where(Ticket.project_id == project_id)).all()
    validations = db.scalars(select(DataValidationRecord).where(DataValidationRecord.project_id == project_id)).all()
    movements = db.scalars(
        select(TicketMovement)
        .join(Ticket)
        .where(Ticket.project_id == project_id)
        .order_by(TicketMovement.movement_date.desc())
        .limit(12)
    ).all()

    blockers: list[Any] = [p for p in pendencies if p.blocks_go_live and p.status in OPEN_WORK_STATUSES]
    blockers += [t for t in tasks if t.blocks_go_live and t.status in OPEN_WORK_STATUSES]
    blockers += [t for t in tickets if t.blocks_go_live and t.status in OPEN_TICKET_STATUSES]

    owner_stats = defaultdict(lambda: {"open": 0, "done": 0, "total": 0})
    for item in [*tasks, *pendencies]:
        if item.responsible:
            row = owner_stats[item.responsible.full_name]
            row["total"] += 1
            if item.status in DONE_WORK_STATUSES:
                row["done"] += 1
            else:
                row["open"] += 1

    stage_status_counts = Counter(row["status"] for row in stage_rows if row["stage"].stage_number > 0)
    module_status_counts = Counter(row["status"] for row in module_rows)
    ticket_status_counts = Counter(ticket.status for ticket in tickets)
    ticket_waiting_counts = Counter(ticket.waiting_on for ticket in tickets if ticket.status in OPEN_TICKET_STATUSES)
    ticket_urgency_counts = Counter(ticket.urgency for ticket in tickets if ticket.status in OPEN_TICKET_STATUSES)

    today = date.today()
    aging = {"0–3 dias": 0, "4–7 dias": 0, "8–15 dias": 0, "16+ dias": 0}
    stale_tickets = []
    for ticket in tickets:
        if ticket.status not in OPEN_TICKET_STATUSES:
            continue
        idle = max(0, (today - (ticket.updated_at.date() if ticket.updated_at else today)).days)
        if idle <= 3:
            aging["0–3 dias"] += 1
        elif idle <= 7:
            aging["4–7 dias"] += 1
        elif idle <= 15:
            aging["8–15 dias"] += 1
        else:
            aging["16+ dias"] += 1
        if idle >= 7:
            stale_tickets.append((ticket, idle))
    stale_tickets.sort(key=lambda x: -x[1])

    imported_records = sum(item.imported_count for item in imports)
    source_records = sum(item.source_count for item in imports)
    import_errors = sum(item.error_count for item in imports)
    import_success_rate = round((imported_records / source_records) * 100, 1) if source_records else 0
    validation_total = len(validations)
    validation_done = sum(1 for item in validations if item.status == "VALIDADO")
    validation_rate = round((validation_done / validation_total) * 100, 1) if validation_total else 0

    current_stage = next(
        (
            row for row in stage_rows
            if row["stage"].stage_number > 0 and row["status"] not in {"CONCLUIDO", "NAO_APLICAVEL"}
        ),
        None,
    )
    completed_stages = sum(1 for row in stage_rows if row["stage"].stage_number > 0 and row["status"] == "CONCLUIDO")
    awaiting_stages = sum(1 for row in stage_rows if row["status"] == "AGUARDANDO_APROVACAO")
    blocked_stages = sum(1 for row in stage_rows if row["status"] == "BLOQUEADO")
    open_tickets = sum(1 for ticket in tickets if ticket.status in OPEN_TICKET_STATUSES)
    resolved_tickets = sum(1 for ticket in tickets if ticket.status in DONE_TICKET_STATUSES)

    can_go_live = (
        not blockers
        and bool(stage_rows)
        and all(
            row["status"] in {"CONCLUIDO", "NAO_APLICAVEL"}
            for row in stage_rows
            if row["stage"].stage_number > 0
        )
    )

    return {
        "project_progress": project_progress_from_stages(stage_rows) if stage_rows else project_progress(db, project_id),
        "stages": stage_rows,
        "modules": module_rows,
        "current_stage": current_stage,
        "stages_completed": completed_stages,
        "stages_awaiting": awaiting_stages,
        "stages_blocked": blocked_stages,
        "stages_total": sum(1 for row in stage_rows if row["stage"].stage_number > 0),
        "activities_total": sum(row["activity_count"] for row in stage_rows),
        "activities_completed": sum(row["completed_count"] for row in stage_rows),
        "activities_awaiting": sum(row["awaiting_count"] for row in stage_rows),
        "modules_completed": module_status_counts["CONCLUIDO"],
        "modules_in_progress": module_status_counts["EM_ANDAMENTO"],
        "modules_blocked": module_status_counts["BLOQUEADO"] + module_status_counts["BLOQUEADO_DEPENDENCIA"],
        "tasks_open": sum(1 for item in tasks if item.status in OPEN_WORK_STATUSES),
        "pendencies_open": sum(1 for item in pendencies if item.status in OPEN_WORK_STATUSES),
        "imported_records": imported_records,
        "source_records": source_records,
        "import_errors": import_errors,
        "import_success_rate": import_success_rate,
        "validation_total": validation_total,
        "validation_done": validation_done,
        "validation_rate": validation_rate,
        "tickets_total": len(tickets),
        "tickets_open": open_tickets,
        "tickets_resolved": resolved_tickets,
        "tickets_stale": len(stale_tickets),
        "stale_tickets": stale_tickets[:8],
        "blockers": blockers,
        "can_go_live": can_go_live,
        "owner_stats": sorted(owner_stats.items(), key=lambda x: (-x[1]["open"], x[0])),
        "recent_movements": movements,
        "stage_status_chart": [
            {"label": label, "value": value}
            for label, value in stage_status_counts.items()
        ],
        "ticket_status_chart": [
            {"label": label, "value": value}
            for label, value in ticket_status_counts.items()
        ],
        "ticket_waiting_chart": [
            {"label": label, "value": value}
            for label, value in ticket_waiting_counts.items()
        ],
        "ticket_urgency_chart": [
            {"label": label, "value": value}
            for label, value in ticket_urgency_counts.items()
        ],
        "ticket_aging_chart": [
            {"label": label, "value": value}
            for label, value in aging.items()
        ],
    }
