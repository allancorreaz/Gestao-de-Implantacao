from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    AccessLog,
    AuditLog,
    CRMInteraction,
    DataValidationRecord,
    DatabaseChangeAudit,
    DecisionRecord,
    ImportBatch,
    ImportJob,
    ImplementationActivity,
    Module,
    PendingItem,
    Project,
    Task,
    TaskStatusHistory,
    Ticket,
    TicketAttachment,
    TicketMovement,
    User,
)
from .services import activity_progress, activity_status, module_metrics_bulk, stage_metrics_bulk
from .xlsx_utils import build_xlsx

LABELS = {
    "NAO_INICIADO": "Não iniciado",
    "EM_ANDAMENTO": "Em andamento",
    "BLOQUEADO": "Bloqueado",
    "BLOQUEADO_DEPENDENCIA": "Bloqueado por dependência",
    "AGUARDANDO_APROVACAO": "Aguardando aprovação",
    "NAO_APLICAVEL": "Não aplicável",
    "CONCLUIDO": "Concluído",
    "ABERTA": "Aberta",
    "CONCLUIDA": "Concluída",
    "RESOLVIDA": "Resolvida",
    "ABERTO": "Aberto",
    "EM_ATENDIMENTO": "Em atendimento",
    "AGUARDANDO_FLEX": "Aguardando Flex Smart",
    "AGUARDANDO_CAVAGUTI": "Aguardando Cavaguti",
    "REABERTO": "Reaberto",
    "RESOLVIDO": "Resolvido",
    "FECHADO": "Fechado",
    "CANCELADO": "Cancelado",
    "PENDENTE": "Pendente",
    "EM_VALIDACAO": "Em validação",
    "VALIDADO": "Validado",
    "COM_ERRO": "Com erro",
    "ABERTURA": "Abertura",
    "RESPOSTA": "Resposta",
    "SOLICITACAO": "Solicitação",
    "REUNIAO": "Reunião",
    "ENCERRAMENTO": "Encerramento",
}


def label(value: Any) -> str:
    text = str(value or "")
    return LABELS.get(text, text.replace("_", " ").title())


def yes_no(value: bool) -> str:
    return "Sim" if value else "Não"


def full_report_xlsx(db: Session, project: Project) -> bytes:
    stage_rows = stage_metrics_bulk(db, project.id)
    module_rows = module_metrics_bulk(db, project.id)
    activities = db.scalars(
        select(ImplementationActivity)
        .where(ImplementationActivity.project_id == project.id)
        .order_by(ImplementationActivity.display_order)
    ).all()
    tickets = db.scalars(
        select(Ticket).where(Ticket.project_id == project.id).order_by(Ticket.updated_at.desc())
    ).all()
    movements = db.scalars(
        select(TicketMovement).join(Ticket).where(Ticket.project_id == project.id).order_by(TicketMovement.movement_date.desc())
    ).all()
    attachments = db.scalars(
        select(TicketAttachment).join(Ticket).where(Ticket.project_id == project.id).order_by(TicketAttachment.created_at.desc())
    ).all()
    pendencies = db.scalars(select(PendingItem).where(PendingItem.project_id == project.id).order_by(PendingItem.id.desc())).all()
    tasks = db.scalars(select(Task).where(Task.project_id == project.id).order_by(Task.id.desc())).all()
    imports = db.scalars(select(ImportBatch).where(ImportBatch.project_id == project.id).order_by(ImportBatch.id.desc())).all()
    validations = db.scalars(
        select(DataValidationRecord).where(DataValidationRecord.project_id == project.id).order_by(DataValidationRecord.entity_type, DataValidationRecord.record_identifier)
    ).all()
    decisions = db.scalars(
        select(DecisionRecord).where(DecisionRecord.project_id == project.id).order_by(DecisionRecord.decision_date.desc())
    ).all()
    users = db.scalars(select(User).order_by(User.full_name)).all()
    crm = db.scalars(select(CRMInteraction).where(CRMInteraction.project_id == project.id).order_by(CRMInteraction.created_at.desc())).all()
    task_history = db.scalars(select(TaskStatusHistory).join(Task).where(Task.project_id == project.id).order_by(TaskStatusHistory.changed_at.desc())).all()
    audit_logs = db.scalars(select(AuditLog).where(AuditLog.project_id == project.id).order_by(AuditLog.created_at.desc())).all()
    db_audit = db.scalars(select(DatabaseChangeAudit).order_by(DatabaseChangeAudit.changed_at.desc())).all()
    import_jobs = db.scalars(select(ImportJob).where(ImportJob.project_id == project.id).order_by(ImportJob.started_at.desc())).all()
    access_logs = db.scalars(select(AccessLog).order_by(AccessLog.created_at.desc())).all()

    tickets_by_activity: dict[int, list[Ticket]] = {}
    for ticket in tickets:
        if ticket.activity_id:
            tickets_by_activity.setdefault(ticket.activity_id, []).append(ticket)

    official_stages = [row for row in stage_rows if row["stage"].stage_number > 0 and row["status"] != "NAO_APLICAVEL"]
    overall_progress = round(sum(row["progress"] for row in official_stages) / len(official_stages)) if official_stages else 0
    blockers = sum(row["blocking_tickets"] for row in stage_rows) + sum(1 for p in pendencies if p.blocks_go_live and p.status != "RESOLVIDA") + sum(1 for t in tasks if t.blocks_go_live and t.status != "CONCLUIDA")
    open_tickets = sum(1 for t in tickets if t.status not in {"RESOLVIDO", "FECHADO", "CANCELADO"})

    sheets = [
        {
            "name": "Resumo Executivo",
            "title": f"Resumo Executivo — {project.name}",
            "headers": ["Indicador", "Valor", "Detalhamento"],
            "rows": [
                ["Percentual geral da implantação", f"{overall_progress}%", "Calculado pelas etapas oficiais aplicáveis"],
                ["Etapas oficiais", len(official_stages), "Etapas 1 a 32, excluindo não aplicáveis"],
                ["Etapas concluídas", sum(1 for row in official_stages if row["status"] == "CONCLUIDO"), ""],
                ["Etapas aguardando aprovação", sum(1 for row in official_stages if row["status"] == "AGUARDANDO_APROVACAO"), ""],
                ["Etapas bloqueadas", sum(1 for row in official_stages if row["status"] == "BLOQUEADO"), ""],
                ["Atividades do modelo", len(activities), "Modelo oficial Flex Smart"],
                ["Tickets cadastrados", len(tickets), "Cadastro manual / importação XLSX"],
                ["Tickets abertos", open_tickets, ""],
                ["Bloqueadores da virada", blockers, "Tickets, pendências e tarefas impeditivas"],
                ["Registros importados", sum(item.imported_count for item in imports), ""],
                ["Erros de importação", sum(item.error_count for item in imports), ""],
                ["Registros validados", sum(1 for item in validations if item.status == "VALIDADO"), f"de {len(validations)} registros listados"],
                ["Data prevista da virada", project.planned_go_live, ""],
                ["Relatório gerado", datetime.now(), ""],
            ],
            "widths": [34, 24, 55],
        },
        {
            "name": "Etapas",
            "title": "Etapas Oficiais da Implantação",
            "headers": ["Etapa", "Nome", "Status Automático", "Progresso", "Atividades", "Aplicáveis", "Concluídas", "Aguardando aprovação", "Em andamento", "Bloqueadas", "Não iniciadas", "Não aplicáveis", "Tickets abertos", "Tickets bloqueadores", "Prazo", "Responsável"],
            "rows": [[
                row["stage"].stage_number,
                row["stage"].name,
                label(row["status"]),
                f'{row["progress"]}%',
                row["activity_count"],
                row["applicable_count"],
                row["completed_count"],
                row["awaiting_count"],
                row["in_progress_count"],
                row["blocked_count"],
                row["not_started_count"],
                row["not_applicable_count"],
                row["tickets_open"],
                row["blocking_tickets"],
                row["stage"].due_date,
                row["stage"].owner.full_name if row["stage"].owner else "",
            ] for row in stage_rows],
            "widths": [9, 32, 24, 12, 12, 12, 12, 18, 14, 12, 14, 14, 14, 18, 14, 24],
        },
        {
            "name": "Atividades",
            "title": "Atividades do Modelo Flex Smart",
            "headers": ["Etapa", "ID Tarefa", "Título", "Tipo", "Setor", "Pauta", "Módulo Cavaguti", "Aplicável", "Status Automático", "Progresso", "Iniciada", "Execução concluída", "Aprovada", "Responsável Cavaguti", "Responsável Flex", "Prazo", "Tickets vinculados", "Notas"],
            "rows": [[
                activity.stage.stage_number,
                activity.external_task_id,
                activity.title,
                activity.task_type,
                activity.sector,
                activity.agenda,
                activity.module.name if activity.module else "",
                yes_no(activity.applicable),
                label(activity_status(activity, tickets_by_activity.get(activity.id, []))),
                f'{activity_progress(activity, tickets_by_activity.get(activity.id, []))}%',
                yes_no(activity.started),
                yes_no(activity.completed),
                yes_no(activity.approved),
                activity.responsible_cavaguti.full_name if activity.responsible_cavaguti else "",
                activity.responsible_flex.full_name if activity.responsible_flex else "",
                activity.due_date,
                ", ".join(ticket.ticket_number for ticket in tickets_by_activity.get(activity.id, [])),
                activity.notes,
            ] for activity in activities],
            "widths": [9, 12, 42, 20, 24, 46, 28, 11, 24, 11, 10, 16, 11, 24, 24, 14, 20, 42],
        },
        {
            "name": "Tickets",
            "title": "Tickets Movidesk Cadastrados no Portal",
            "headers": ["Número", "Título", "Status", "Urgência", "Aguardando", "Categoria", "Serviço", "Módulo", "Etapa", "ID Atividade", "Solicitante", "Responsável Movidesk", "Abertura", "Última atualização", "Prazo", "Bloqueia virada", "Movimentações", "URL", "Tags", "Justificativa", "Descrição", "Ações consolidadas", "Notas internas"],
            "rows": [[
                ticket.ticket_number,
                ticket.title,
                label(ticket.status),
                ticket.urgency,
                label(ticket.waiting_on),
                ticket.category,
                ticket.service,
                ticket.module.name if ticket.module else "",
                ticket.stage.stage_number if ticket.stage else "",
                ticket.activity.external_task_id if ticket.activity else "",
                ticket.requester,
                ticket.movidesk_owner,
                ticket.opened_at,
                ticket.updated_at,
                ticket.due_date,
                yes_no(ticket.blocks_go_live),
                len(ticket.movements),
                ticket.ticket_url,
                ticket.tags,
                ticket.justification,
                ticket.description,
                ticket.actions_snapshot,
                ticket.internal_notes,
            ] for ticket in tickets],
            "widths": [13, 46, 22, 12, 22, 24, 24, 28, 9, 13, 22, 24, 18, 18, 14, 16, 14, 38, 28, 40, 55, 75, 45],
        },
        {
            "name": "Movimentações",
            "title": "Histórico de Movimentações dos Tickets",
            "headers": ["Ticket", "Nº ação Movidesk", "Data", "Autor", "Organização", "Tipo", "Descrição", "Status após", "Aguardando após", "Origem", "Evidência URL", "Registrado por"],
            "rows": [[
                movement.ticket.ticket_number,
                movement.external_action_number,
                movement.movement_date,
                movement.author,
                movement.organization,
                label(movement.movement_type),
                movement.description,
                label(movement.status_after),
                label(movement.waiting_on_after),
                movement.source_origin,
                movement.evidence_url,
                movement.created_by.full_name if movement.created_by else "",
            ] for movement in movements],
            "widths": [13, 16, 19, 24, 20, 18, 70, 22, 22, 24, 40, 24],
        },
        {
            "name": "Anexos Tickets",
            "title": "Metadados dos Arquivos Anexados aos Tickets",
            "headers": ["ID", "Ticket", "Nº ação Movidesk", "Arquivo original", "Tipo", "Tamanho (bytes)", "SHA-256", "Descrição", "Enviado por", "Data", "Caminho relativo"],
            "rows": [[
                attachment.id,
                attachment.ticket.ticket_number,
                attachment.movement.external_action_number if attachment.movement else "",
                attachment.original_name,
                attachment.content_type,
                attachment.size_bytes,
                attachment.sha256,
                attachment.description,
                attachment.uploaded_by.full_name if attachment.uploaded_by else "",
                attachment.created_at,
                attachment.relative_path,
            ] for attachment in attachments],
            "widths": [8, 13, 16, 48, 28, 16, 66, 55, 25, 19, 46],
        },
        {
            "name": "Módulos",
            "title": "Módulos e Critérios de Validação",
            "headers": ["Módulo", "Status Automático", "Progresso", "Validações concluídas", "Validações totais", "Critérios aprovados", "Critérios totais", "Tickets abertos", "Bloqueadores", "Responsável Cavaguti", "Responsável Flex", "Prazo"],
            "rows": [[
                row["module"].name,
                label(row["status"]),
                f'{row["progress"]}%',
                row["validations_done"],
                row["validations_total"],
                row["criteria_done"],
                row["criteria_total"],
                row["tickets_open"],
                len(row["blockers"]),
                row["module"].cavaguti_owner.full_name if row["module"].cavaguti_owner else "",
                row["module"].flex_owner.full_name if row["module"].flex_owner else "",
                row["module"].due_date,
            ] for row in module_rows],
            "widths": [32, 24, 12, 18, 16, 18, 15, 14, 12, 24, 24, 14],
        },
        {
            "name": "Pendências",
            "title": "Pendências Classificadas",
            "headers": ["Título", "Módulo", "Status", "Classificação", "Prioridade", "Impacto", "Responsável", "Prazo", "Bloqueia virada", "Descrição"],
            "rows": [[item.title, item.module.name if item.module else "Geral", label(item.status), item.classification, item.priority, item.impact, item.responsible.full_name if item.responsible else "", item.due_date, yes_no(item.blocks_go_live), item.description] for item in pendencies],
            "widths": [46, 28, 20, 20, 12, 12, 24, 14, 16, 55],
        },
        {
            "name": "Tarefas",
            "title": "Tarefas da Implantação",
            "headers": ["Título", "Módulo", "Status", "Prioridade", "Impacto", "Responsável", "Prazo", "Bloqueia virada", "Descrição"],
            "rows": [[item.title, item.module.name if item.module else "Geral", label(item.status), item.priority, item.impact, item.responsible.full_name if item.responsible else "", item.due_date, yes_no(item.blocks_go_live), item.description] for item in tasks],
            "widths": [46, 28, 20, 12, 12, 24, 14, 16, 55],
        },
        {
            "name": "Importações",
            "title": "Controle das Importações de Dados",
            "headers": ["Entidade", "Arquivo", "Origem", "Importados", "Erros", "Taxa de sucesso", "Status", "Responsável", "Início", "Conclusão", "Notas"],
            "rows": [[item.entity_type, item.file_name, item.source_count, item.imported_count, item.error_count, f'{round(item.imported_count / item.source_count * 100, 2) if item.source_count else 0}%', label(item.status), item.responsible.full_name if item.responsible else "", item.started_at, item.finished_at, item.notes] for item in imports],
            "widths": [24, 32, 14, 14, 12, 16, 20, 24, 18, 18, 50],
        },
        {
            "name": "Validações",
            "title": "Amostragem de Dados para Validação",
            "headers": ["Tipo", "Identificador", "Descrição", "Status", "Responsável", "Problemas", "Atualização", "Notas"],
            "rows": [[item.entity_type, item.record_identifier, item.description, label(item.status), item.assigned_to.full_name if item.assigned_to else "", item.found_issues, item.updated_at, item.notes] for item in validations],
            "widths": [18, 20, 40, 20, 24, 12, 18, 55],
        },
        {
            "name": "Decisões",
            "title": "Registro de Decisões da Implantação",
            "headers": ["Data", "Título", "Módulo", "Decisão", "Motivo", "Impacto", "Decidido por", "Status"],
            "rows": [[item.decision_date, item.title, item.module.name if item.module else "Geral", item.decision, item.reason, item.impact, item.decided_by.full_name if item.decided_by else "", label(item.status)] for item in decisions],
            "widths": [14, 42, 28, 70, 55, 12, 24, 18],
        },
    ]
    sheets.extend([
        {
            "name": "Usuários",
            "title": "Usuários e Perfis de Acesso",
            "headers": ["ID", "Usuário", "Nome", "E-mail", "Perfil", "Administrador principal", "Organização", "Ativo", "Troca de senha pendente", "Criado em", "Último acesso", "Última saída", "Último IP", "Falhas recentes"],
            "rows": [[u.id, u.username, u.full_name, u.email, u.role, yes_no(u.is_super_admin), u.organization, yes_no(u.active), yes_no(u.must_change_password), u.created_at, u.last_login_at, u.last_logout_at, u.last_login_ip, u.failed_login_count] for u in users],
            "widths": [8, 20, 32, 34, 16, 22, 20, 10, 22, 19, 19, 19, 18, 14],
        },
        {
            "name": "CRM Interno",
            "title": "Observações, Perguntas e Evidências",
            "headers": ["ID", "Entidade", "ID entidade", "Tipo", "Assunto", "Conteúdo", "Status", "Criado por", "Atribuído a", "Criado em", "Atualizado em"],
            "rows": [[i.id, i.entity_type, i.entity_id, i.interaction_type, i.subject, i.content, label(i.status), i.created_by.full_name if i.created_by else "", i.assigned_to.full_name if i.assigned_to else "", i.created_at, i.updated_at] for i in crm],
            "widths": [8, 16, 12, 18, 42, 75, 18, 24, 24, 19, 19],
        },
        {
            "name": "Histórico Tarefas",
            "title": "Histórico de Alterações das Tarefas",
            "headers": ["Tarefa ID", "Tarefa", "Status anterior", "Novo status", "Comentário", "Alterado por", "Data"],
            "rows": [[h.task_id, h.task.title if h.task else "", label(h.old_status), label(h.new_status), h.comment, h.changed_by.full_name if h.changed_by else "", h.changed_at] for h in task_history],
            "widths": [12, 46, 20, 20, 65, 24, 19],
        },
        {
            "name": "Acessos",
            "title": "Acessos, Saídas e Tentativas de Login",
            "headers": ["ID", "Data", "Usuário", "Usuário informado", "Evento", "Sucesso", "IP", "Navegador", "Detalhes"],
            "rows": [[a.id, a.created_at, a.user.full_name if a.user else "", a.username_attempted, a.event_type, yes_no(a.success), a.ip_address, a.user_agent, a.details] for a in access_logs],
            "widths": [8, 19, 28, 22, 16, 12, 18, 55, 55],
        },
        {
            "name": "Auditoria Aplicação",
            "title": "Auditoria de Operações no Portal",
            "headers": ["ID", "Data", "Usuário", "Ação", "Entidade", "ID entidade", "Descrição", "Antes JSON", "Depois JSON", "IP", "Navegador"],
            "rows": [[a.id, a.created_at, a.user.full_name if a.user else "", a.action, a.entity_type, a.entity_id, a.description, a.before_json, a.after_json, a.ip_address, a.user_agent] for a in audit_logs],
            "widths": [8, 19, 24, 20, 20, 12, 55, 65, 65, 18, 50],
        },
        {
            "name": "Auditoria SQL",
            "title": "Alterações Diretas Capturadas no SQL Server",
            "headers": ["ID", "Data", "Tabela", "Operação", "Login SQL", "Máquina", "Aplicação", "Inseridos JSON", "Excluídos JSON"],
            "rows": [[a.id, a.changed_at, a.table_name, a.operation, a.login_name, a.host_name, a.app_name, a.inserted_json, a.deleted_json] for a in db_audit],
            "widths": [8, 19, 28, 14, 28, 24, 28, 80, 80],
        },
        {
            "name": "Histórico Importações",
            "title": "Histórico de Importações XLSX e CSV",
            "headers": ["ID", "Cadastro", "Arquivo", "Formato", "Modo", "Status", "Linhas", "Criados", "Atualizados", "Ignorados", "Erros", "Detalhes", "Responsável", "Início", "Fim"],
            "rows": [[j.id, j.registry, j.file_name, j.file_format, j.mode, j.status, j.rows_read, j.created_count, j.updated_count, j.skipped_count, j.error_count, j.error_details, j.created_by.full_name if j.created_by else "", j.started_at, j.finished_at] for j in import_jobs],
            "widths": [8, 24, 36, 12, 12, 18, 10, 10, 12, 10, 10, 65, 24, 19, 19],
        },
    ])
    return build_xlsx(sheets, f"Relatório Completo — {project.name}")


MOVIDESK_EXPORT_HEADERS = [
    "Número",
    "Assunto",
    "Responsável",
    "Categoria",
    "Urgência",
    "Data da última ação",
    "Status",
    "Justificativa",
    "Descrição do Ticket",
    "Ações",
]


def _movidesk_workbook(rows: list[list[Any]], title: str) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Tickets"
    sheet.append(MOVIDESK_EXPORT_HEADERS)
    for row in rows:
        sheet.append(row)

    header_fill = PatternFill("solid", fgColor="175C8C")
    for cell in sheet[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = f"A1:J{max(1, sheet.max_row)}"
    widths = [14, 52, 28, 30, 15, 22, 24, 38, 75, 95]
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[chr(64 + index)].width = width
    for row in sheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    if sheet.max_row >= 2:
        table = Table(displayName="TicketsMovidesk", ref=f"A1:J{sheet.max_row}")
        table.tableStyleInfo = TableStyleInfo(
            name="TableStyleMedium2", showFirstColumn=False, showLastColumn=False,
            showRowStripes=True, showColumnStripes=False,
        )
        sheet.add_table(table)
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    sheet.oddHeader.center.text = title
    out = io.BytesIO()
    workbook.save(out)
    return out.getvalue()


def ticket_template_xlsx() -> bytes:
    """Modelo idêntico ao relatório de tickets informado pelo usuário.

    A planilha possui uma única aba e exatamente as dez colunas exportadas
    pelo Movidesk. Ela pode ser preenchida manualmente ou substituída pelo
    arquivo exportado do próprio atendimento.
    """
    return _movidesk_workbook([], "Modelo de importação — Tickets Movidesk")


def _movement_text(movement: TicketMovement) -> str:
    header = movement.movement_date.strftime("%d/%m/%Y %H:%M")
    action_label = f"Ação #{movement.external_action_number}" if movement.external_action_number else ""
    details = " | ".join(filter(None, [action_label, movement.author, movement.organization, label(movement.movement_type)]))
    if details:
        header = f"{header} | {details}"
    return f"{header}\n{movement.description}".strip()


def tickets_export_xlsx(db: Session, project: Project) -> bytes:
    tickets = db.scalars(
        select(Ticket).where(Ticket.project_id == project.id).order_by(Ticket.ticket_number)
    ).all()
    rows: list[list[Any]] = []
    for ticket in tickets:
        movements = sorted(ticket.movements, key=lambda item: (item.movement_date, item.id))
        actions = "\n\n".join(_movement_text(item) for item in movements)
        rows.append([
            ticket.ticket_number,
            ticket.title,
            ticket.movidesk_owner,
            ticket.category,
            ticket.urgency,
            ticket.updated_at,
            label(ticket.status),
            ticket.justification,
            ticket.description,
            actions,
        ])
    return _movidesk_workbook(rows, f"Tickets — {project.name}")

def tickets_export_csv(db: Session, project: Project) -> bytes:
    """Exporta os tickets no mesmo modelo de uma única página do Movidesk."""
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    writer.writerow(MOVIDESK_EXPORT_HEADERS)
    tickets = db.scalars(
        select(Ticket).where(Ticket.project_id == project.id).order_by(Ticket.ticket_number)
    ).all()
    for ticket in tickets:
        movements = sorted(ticket.movements, key=lambda item: (item.movement_date, item.id))
        actions = "\n\n".join(_movement_text(item) for item in movements)
        writer.writerow([
            ticket.ticket_number, ticket.title, ticket.movidesk_owner, ticket.category,
            ticket.urgency, ticket.updated_at.strftime("%d/%m/%Y %H:%M") if ticket.updated_at else "",
            label(ticket.status), ticket.justification, ticket.description, actions,
        ])
    return ("\ufeff" + output.getvalue()).encode("utf-8")

