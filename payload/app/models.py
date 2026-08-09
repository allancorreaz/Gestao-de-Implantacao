from __future__ import annotations

from datetime import date, datetime
from typing import Optional

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    full_name: Mapped[str] = mapped_column(String(140))
    email: Mapped[str] = mapped_column(String(180), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[str] = mapped_column(String(30), default="PADRAO", index=True)
    organization: Mapped[str] = mapped_column(String(80), default="Cavaguti")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    last_login_ip: Mapped[str] = mapped_column(String(80), default="")
    failed_login_count: Mapped[int] = mapped_column(Integer, default=0)
    is_super_admin: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    last_logout_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(180))
    client_name: Mapped[str] = mapped_column(String(120))
    provider_name: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(30), default="EM_ANDAMENTO")
    planned_go_live: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    modules: Mapped[list["Module"]] = relationship(back_populates="project", cascade="all, delete-orphan")
    stages: Mapped[list["ImplementationStage"]] = relationship(back_populates="project", cascade="all, delete-orphan")


class Module(Base):
    __tablename__ = "modules"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="NAO_INICIADO")
    weight: Mapped[float] = mapped_column(Float, default=1.0)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    cavaguti_owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    flex_owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)

    project: Mapped[Project] = relationship(back_populates="modules")
    cavaguti_owner: Mapped[Optional[User]] = relationship(foreign_keys=[cavaguti_owner_id])
    flex_owner: Mapped[Optional[User]] = relationship(foreign_keys=[flex_owner_id])
    validation_items: Mapped[list["ValidationItem"]] = relationship(back_populates="module", cascade="all, delete-orphan")
    approval_criteria: Mapped[list["ApprovalCriterion"]] = relationship(back_populates="module", cascade="all, delete-orphan")


class ValidationItem(Base):
    __tablename__ = "validation_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"), index=True)
    category: Mapped[str] = mapped_column(String(100), default="Geral")
    title: Mapped[str] = mapped_column(String(220))
    description: Mapped[str] = mapped_column(Text, default="")
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    responsible_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    evidence: Mapped[str] = mapped_column(Text, default="")

    module: Mapped[Module] = relationship(back_populates="validation_items")
    responsible: Mapped[Optional[User]] = relationship()


class ApprovalCriterion(Base):
    __tablename__ = "approval_criteria"

    id: Mapped[int] = mapped_column(primary_key=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"), index=True)
    title: Mapped[str] = mapped_column(String(220))
    description: Mapped[str] = mapped_column(Text, default="")
    target: Mapped[str] = mapped_column(String(160), default="Concluído")
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    approver_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    evidence: Mapped[str] = mapped_column(Text, default="")

    module: Mapped[Module] = relationship(back_populates="approval_criteria")
    approver: Mapped[Optional[User]] = relationship()


class DataValidationRecord(Base):
    __tablename__ = "data_validation_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(50), index=True)
    record_identifier: Mapped[str] = mapped_column(String(120), index=True)
    description: Mapped[str] = mapped_column(String(240), default="")
    status: Mapped[str] = mapped_column(String(30), default="PENDENTE")
    assigned_to_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    found_issues: Mapped[int] = mapped_column(Integer, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    assigned_to: Mapped[Optional[User]] = relationship()


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(80), index=True)
    file_name: Mapped[str] = mapped_column(String(180), default="")
    source_count: Mapped[int] = mapped_column(Integer, default=0)
    imported_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="PENDENTE")
    responsible_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")

    responsible: Mapped[Optional[User]] = relationship()


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    module_id: Mapped[Optional[int]] = mapped_column(ForeignKey("modules.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(220))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="ABERTA", index=True)
    priority: Mapped[str] = mapped_column(String(20), default="MEDIA")
    impact: Mapped[str] = mapped_column(String(20), default="MEDIO")
    responsible_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    blocks_go_live: Mapped[bool] = mapped_column(Boolean, default=False)
    claimed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    module: Mapped[Optional[Module]] = relationship()
    responsible: Mapped[Optional[User]] = relationship(foreign_keys=[responsible_id])
    created_by: Mapped[Optional[User]] = relationship(foreign_keys=[created_by_id])
    status_history: Mapped[list["TaskStatusHistory"]] = relationship(back_populates="task", cascade="all, delete-orphan")


class TaskStatusHistory(Base):
    __tablename__ = "task_status_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    old_status: Mapped[str] = mapped_column(String(30), default="")
    new_status: Mapped[str] = mapped_column(String(30))
    comment: Mapped[str] = mapped_column(Text, default="")
    changed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    task: Mapped[Task] = relationship(back_populates="status_history")
    changed_by: Mapped[Optional[User]] = relationship()


class PendingItem(Base):
    __tablename__ = "pending_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    module_id: Mapped[Optional[int]] = mapped_column(ForeignKey("modules.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(220))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(30), default="ABERTA")
    priority: Mapped[str] = mapped_column(String(20), default="MEDIA")
    impact: Mapped[str] = mapped_column(String(20), default="MEDIO")
    classification: Mapped[str] = mapped_column(String(50), default="PROCESSO")
    responsible_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    blocks_go_live: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    module: Mapped[Optional[Module]] = relationship()
    responsible: Mapped[Optional[User]] = relationship()


class DecisionRecord(Base):
    __tablename__ = "decision_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    module_id: Mapped[Optional[int]] = mapped_column(ForeignKey("modules.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(220))
    decision: Mapped[str] = mapped_column(Text)
    reason: Mapped[str] = mapped_column(Text, default="")
    impact: Mapped[str] = mapped_column(String(20), default="MEDIO")
    decided_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decision_date: Mapped[date] = mapped_column(Date, default=date.today)
    status: Mapped[str] = mapped_column(String(30), default="APLICADA")

    module: Mapped[Optional[Module]] = relationship()
    decided_by: Mapped[Optional[User]] = relationship()


class Dependency(Base):
    __tablename__ = "dependencies"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    predecessor_module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    successor_module_id: Mapped[int] = mapped_column(ForeignKey("modules.id"))
    description: Mapped[str] = mapped_column(Text, default="")
    is_critical: Mapped[bool] = mapped_column(Boolean, default=False)

    predecessor: Mapped[Module] = relationship(foreign_keys=[predecessor_module_id])
    successor: Mapped[Module] = relationship(foreign_keys=[successor_module_id])


class ImplementationStage(Base):
    __tablename__ = "implementation_stages"
    __table_args__ = (UniqueConstraint("project_id", "stage_number", name="uq_stage_project_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    stage_number: Mapped[int] = mapped_column(Integer, index=True)
    name: Mapped[str] = mapped_column(String(180))
    original_label: Mapped[str] = mapped_column(String(240), default="")
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    source_file: Mapped[str] = mapped_column(String(180), default="MODELO_IMPLANTACAO.xlsx")
    imported_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    project: Mapped[Project] = relationship(back_populates="stages")
    owner: Mapped[Optional[User]] = relationship()
    activities: Mapped[list["ImplementationActivity"]] = relationship(back_populates="stage", cascade="all, delete-orphan")


class ImplementationActivity(Base):
    __tablename__ = "implementation_activities"
    __table_args__ = (UniqueConstraint("project_id", "external_task_id", name="uq_activity_external_task"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    stage_id: Mapped[int] = mapped_column(ForeignKey("implementation_stages.id"), index=True)
    module_id: Mapped[Optional[int]] = mapped_column(ForeignKey("modules.id"), nullable=True, index=True)
    external_task_id: Mapped[str] = mapped_column(String(60), index=True)
    source_flag: Mapped[str] = mapped_column(String(40), default="")
    title: Mapped[str] = mapped_column(String(260))
    task_type: Mapped[str] = mapped_column(String(100), default="")
    sector: Mapped[str] = mapped_column(String(140), default="")
    agenda: Mapped[str] = mapped_column(Text, default="")
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    applicable: Mapped[bool] = mapped_column(Boolean, default=True)
    started: Mapped[bool] = mapped_column(Boolean, default=False)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)
    responsible_cavaguti_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    responsible_flex_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    stage: Mapped[ImplementationStage] = relationship(back_populates="activities")
    module: Mapped[Optional[Module]] = relationship()
    responsible_cavaguti: Mapped[Optional[User]] = relationship(foreign_keys=[responsible_cavaguti_id])
    responsible_flex: Mapped[Optional[User]] = relationship(foreign_keys=[responsible_flex_id])
    tickets: Mapped[list["Ticket"]] = relationship(back_populates="activity")


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (UniqueConstraint("project_id", "ticket_number", name="uq_ticket_project_number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    module_id: Mapped[Optional[int]] = mapped_column(ForeignKey("modules.id"), nullable=True, index=True)
    stage_id: Mapped[Optional[int]] = mapped_column(ForeignKey("implementation_stages.id"), nullable=True, index=True)
    activity_id: Mapped[Optional[int]] = mapped_column(ForeignKey("implementation_activities.id"), nullable=True, index=True)
    ticket_number: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(280))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(40), default="ABERTO")
    urgency: Mapped[str] = mapped_column(String(20), default="MEDIA")
    category: Mapped[str] = mapped_column(String(140), default="")
    service: Mapped[str] = mapped_column(String(140), default="")
    requester: Mapped[str] = mapped_column(String(160), default="Cavaguti")
    movidesk_owner: Mapped[str] = mapped_column(String(160), default="")
    waiting_on: Mapped[str] = mapped_column(String(30), default="FLEX_SMART")
    opened_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    blocks_go_live: Mapped[bool] = mapped_column(Boolean, default=False)
    ticket_url: Mapped[str] = mapped_column(String(500), default="")
    tags: Mapped[str] = mapped_column(String(400), default="")
    internal_notes: Mapped[str] = mapped_column(Text, default="")
    justification: Mapped[str] = mapped_column(Text, default="")
    actions_snapshot: Mapped[str] = mapped_column(Text, default="")
    actions_snapshot_hash: Mapped[str] = mapped_column(String(64), default="")
    actions_parser_version: Mapped[int] = mapped_column(Integer, default=0)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)

    module: Mapped[Optional[Module]] = relationship()
    stage: Mapped[Optional[ImplementationStage]] = relationship()
    activity: Mapped[Optional[ImplementationActivity]] = relationship(back_populates="tickets")
    created_by: Mapped[Optional[User]] = relationship()
    movements: Mapped[list["TicketMovement"]] = relationship(back_populates="ticket", cascade="all, delete-orphan")
    attachments: Mapped[list["TicketAttachment"]] = relationship(back_populates="ticket", cascade="all, delete-orphan")


class TicketMovement(Base):
    __tablename__ = "ticket_movements"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    movement_date: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    author: Mapped[str] = mapped_column(String(160), default="")
    organization: Mapped[str] = mapped_column(String(100), default="")
    movement_type: Mapped[str] = mapped_column(String(80), default="ATUALIZACAO")
    external_action_number: Mapped[str] = mapped_column(String(30), default="")
    description: Mapped[str] = mapped_column(Text)
    status_after: Mapped[str] = mapped_column(String(40), default="")
    waiting_on_after: Mapped[str] = mapped_column(String(30), default="")
    evidence_url: Mapped[str] = mapped_column(String(500), default="")
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    source_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True, index=True)
    source_origin: Mapped[str] = mapped_column(String(40), default="MANUAL")

    ticket: Mapped[Ticket] = relationship(back_populates="movements")
    created_by: Mapped[Optional[User]] = relationship()
    attachments: Mapped[list["TicketAttachment"]] = relationship(back_populates="movement")


class TicketAttachment(Base):
    __tablename__ = "ticket_attachments"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id"), index=True)
    movement_id: Mapped[Optional[int]] = mapped_column(ForeignKey("ticket_movements.id"), nullable=True, index=True)
    original_name: Mapped[str] = mapped_column(String(300))
    stored_name: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    relative_path: Mapped[str] = mapped_column(String(500))
    content_type: Mapped[str] = mapped_column(String(180), default="application/octet-stream")
    size_bytes: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="", index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    uploaded_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    ticket: Mapped[Ticket] = relationship(back_populates="attachments")
    movement: Mapped[Optional[TicketMovement]] = relationship(back_populates="attachments")
    uploaded_by: Mapped[Optional[User]] = relationship()


class CRMInteraction(Base):
    __tablename__ = "crm_interactions"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(50), index=True)
    entity_id: Mapped[int] = mapped_column(Integer, index=True)
    interaction_type: Mapped[str] = mapped_column(String(30), default="OBSERVACAO", index=True)
    subject: Mapped[str] = mapped_column(String(220), default="")
    content: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(30), default="ABERTA", index=True)
    parent_id: Mapped[Optional[int]] = mapped_column(ForeignKey("crm_interactions.id"), nullable=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    assigned_to_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    created_by: Mapped[Optional[User]] = relationship(foreign_keys=[created_by_id])
    assigned_to: Mapped[Optional[User]] = relationship(foreign_keys=[assigned_to_id])
    parent: Mapped[Optional["CRMInteraction"]] = relationship(remote_side=[id])


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = {"implicit_returning": False}

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    action: Mapped[str] = mapped_column(String(60), index=True)
    entity_type: Mapped[str] = mapped_column(String(60), default="", index=True)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True, index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    before_json: Mapped[str] = mapped_column(Text, default="")
    after_json: Mapped[str] = mapped_column(Text, default="")
    ip_address: Mapped[str] = mapped_column(String(80), default="")
    user_agent: Mapped[str] = mapped_column(String(500), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    user: Mapped[Optional[User]] = relationship()


class AccessLog(Base):
    __tablename__ = "access_logs"
    __table_args__ = {"implicit_returning": False}

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True, index=True)
    username_attempted: Mapped[str] = mapped_column(String(80), default="", index=True)
    event_type: Mapped[str] = mapped_column(String(30), index=True)
    success: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    ip_address: Mapped[str] = mapped_column(String(80), default="")
    user_agent: Mapped[str] = mapped_column(String(500), default="")
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)

    user: Mapped[Optional[User]] = relationship()


class ImportJob(Base):
    __tablename__ = "import_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    registry: Mapped[str] = mapped_column(String(80), index=True)
    file_name: Mapped[str] = mapped_column(String(220), default="")
    file_format: Mapped[str] = mapped_column(String(10), default="XLSX")
    mode: Mapped[str] = mapped_column(String(20), default="UPSERT")
    status: Mapped[str] = mapped_column(String(30), default="PROCESSANDO")
    rows_read: Mapped[int] = mapped_column(Integer, default=0)
    created_count: Mapped[int] = mapped_column(Integer, default=0)
    updated_count: Mapped[int] = mapped_column(Integer, default=0)
    skipped_count: Mapped[int] = mapped_column(Integer, default=0)
    error_count: Mapped[int] = mapped_column(Integer, default=0)
    error_details: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)

    created_by: Mapped[Optional[User]] = relationship()


class DatabaseChangeAudit(Base):
    """Recebe alterações capturadas por triggers do SQL Server, inclusive via SSMS."""

    __tablename__ = "database_change_audit"
    __table_args__ = {"implicit_returning": False}

    id: Mapped[int] = mapped_column(primary_key=True)
    table_name: Mapped[str] = mapped_column(String(128), index=True)
    operation: Mapped[str] = mapped_column(String(20), index=True)
    login_name: Mapped[str] = mapped_column(String(256), default="")
    host_name: Mapped[str] = mapped_column(String(256), default="")
    app_name: Mapped[str] = mapped_column(String(256), default="")
    changed_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)
    inserted_json: Mapped[str] = mapped_column(Text, default="")
    deleted_json: Mapped[str] = mapped_column(Text, default="")

# ---------------------------------------------------------------------------
# Governança avançada da implantação (V7)
# ---------------------------------------------------------------------------
class ActivityCompletionCriterion(Base):
    __tablename__ = "activity_completion_criteria"
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("implementation_activities.id"), index=True)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    required: Mapped[bool] = mapped_column(Boolean, default=True)
    completed: Mapped[bool] = mapped_column(Boolean, default=False)
    completed_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    evidence: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ActivityApproval(Base):
    __tablename__ = "activity_approvals"
    __table_args__ = (UniqueConstraint("activity_id", "level", name="uq_activity_approval_level"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    activity_id: Mapped[int] = mapped_column(ForeignKey("implementation_activities.id"), index=True)
    level: Mapped[str] = mapped_column(String(30), index=True)  # OPERACIONAL / GERENCIAL
    status: Mapped[str] = mapped_column(String(30), default="PENDENTE")
    approver_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[str] = mapped_column(Text, default="")


class GoLivePlanItem(Base):
    __tablename__ = "go_live_plan_items"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    phase: Mapped[str] = mapped_column(String(40), default="ANTES_DA_VIRADA", index=True)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    planned_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="NAO_INICIADO")
    critical: Mapped[bool] = mapped_column(Boolean, default=False)
    blocks_go_live: Mapped[bool] = mapped_column(Boolean, default=False)
    rollback_action: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[str] = mapped_column(Text, default="")
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ImplementationMeeting(Base):
    __tablename__ = "implementation_meetings"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(240))
    meeting_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    participants: Mapped[str] = mapped_column(Text, default="")
    agenda: Mapped[str] = mapped_column(Text, default="")
    minutes: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class MeetingGeneratedRecord(Base):
    __tablename__ = "meeting_generated_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    meeting_id: Mapped[int] = mapped_column(ForeignKey("implementation_meetings.id"), index=True)
    record_type: Mapped[str] = mapped_column(String(30), index=True)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    responsible_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    generated_entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class DataComparison(Base):
    __tablename__ = "data_comparisons"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(80), index=True)
    description: Mapped[str] = mapped_column(String(240), default="")
    source_system: Mapped[str] = mapped_column(String(80), default="Bimer")
    target_system: Mapped[str] = mapped_column(String(80), default="Flex Smart")
    sample_size: Mapped[int] = mapped_column(Integer, default=0)
    matched_count: Mapped[int] = mapped_column(Integer, default=0)
    divergent_count: Mapped[int] = mapped_column(Integer, default=0)
    missing_count: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(30), default="PENDENTE")
    responsible_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    evidence: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    validated_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class ImplementationRisk(Base):
    __tablename__ = "implementation_risks"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(240))
    description: Mapped[str] = mapped_column(Text, default="")
    probability: Mapped[str] = mapped_column(String(20), default="MEDIA")
    impact: Mapped[str] = mapped_column(String(20), default="MEDIO")
    score: Mapped[int] = mapped_column(Integer, default=4, index=True)
    status: Mapped[str] = mapped_column(String(30), default="ABERTO")
    owner_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    preventive_action: Mapped[str] = mapped_column(Text, default="")
    contingency_plan: Mapped[str] = mapped_column(Text, default="")
    due_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class FriendlyHistory(Base):
    __tablename__ = "friendly_history"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    entity_type: Mapped[str] = mapped_column(String(60), index=True)
    entity_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    summary: Mapped[str] = mapped_column(String(300))
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, index=True)


class WeeklyExecutiveSnapshot(Base):
    __tablename__ = "weekly_executive_snapshots"
    __table_args__ = (UniqueConstraint("project_id", "reference_date", name="uq_snapshot_project_date"), {"implicit_returning": False})
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    reference_date: Mapped[date] = mapped_column(Date, index=True)
    progress_percent: Mapped[float] = mapped_column(Float, default=0)
    confidence_percent: Mapped[float] = mapped_column(Float, default=0)
    open_blockers: Mapped[int] = mapped_column(Integer, default=0)
    critical_risks: Mapped[int] = mapped_column(Integer, default=0)
    overdue_tasks: Mapped[int] = mapped_column(Integer, default=0)
    stale_tickets: Mapped[int] = mapped_column(Integer, default=0)
    go_live_readiness: Mapped[float] = mapped_column(Float, default=0)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)


class TrainingRecord(Base):
    __tablename__ = "training_records"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    stage_id: Mapped[Optional[int]] = mapped_column(ForeignKey("implementation_stages.id"), nullable=True, index=True)
    activity_id: Mapped[Optional[int]] = mapped_column(ForeignKey("implementation_activities.id"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(240))
    training_type: Mapped[str] = mapped_column(String(60), default="TREINAMENTO")
    status: Mapped[str] = mapped_column(String(30), default="PLANEJADO")
    scheduled_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime, nullable=True)
    responsible_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    participants: Mapped[str] = mapped_column(Text, default="")
    training_url: Mapped[str] = mapped_column(String(700), default="")
    recording_url: Mapped[str] = mapped_column(String(700), default="")
    material_url: Mapped[str] = mapped_column(String(700), default="")
    observations: Mapped[str] = mapped_column(Text, default="")
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class ProjectResource(Base):
    __tablename__ = "project_resources"
    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    resource_type: Mapped[str] = mapped_column(String(60), default="LINK")
    title: Mapped[str] = mapped_column(String(240))
    url: Mapped[str] = mapped_column(String(900), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    visible_to_all: Mapped[bool] = mapped_column(Boolean, default=True)
    display_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_by_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)





