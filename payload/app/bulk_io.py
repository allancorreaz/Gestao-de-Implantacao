from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .audit import log_event, model_snapshot
from .auth import ROLE_ADMIN, VALID_ROLES, hash_password, is_super_admin, validate_password_strength
from .models import (
    AccessLog,
    ApprovalCriterion,
    AuditLog,
    CRMInteraction,
    DataValidationRecord,
    DatabaseChangeAudit,
    DecisionRecord,
    Dependency,
    ImplementationActivity,
    ImplementationStage,
    ImportBatch,
    ImportJob,
    Module,
    PendingItem,
    Project,
    ProjectResource,
    Task,
    TaskStatusHistory,
    Ticket,
    TicketMovement,
    TrainingRecord,
    User,
    ValidationItem,
)


@dataclass(frozen=True)
class FieldSpec:
    header: str
    attr: str
    kind: str = "str"
    required: bool = False
    choices: tuple[str, ...] = ()
    readonly: bool = False
    description: str = ""


@dataclass(frozen=True)
class RegistrySpec:
    key: str
    label: str
    model: type
    fields: tuple[FieldSpec, ...]
    unique_attrs: tuple[str, ...] = ()
    project_scoped: bool = False
    export_only: bool = False
    order_attr: str = "id"
    notes: str = ""


BOOL_CHOICES = ("Sim", "Não")
STATUS_TASK = ("ABERTA", "ASSUMIDA", "EM_ANDAMENTO", "AGUARDANDO", "CONCLUIDA", "CANCELADA")
PRIORITIES = ("BAIXA", "MEDIA", "ALTA", "CRITICA")
IMPACTS = ("BAIXO", "MEDIO", "ALTO", "CRITICO")


def f(header: str, attr: str, kind: str = "str", required: bool = False, choices=(), readonly=False, description=""):
    return FieldSpec(header, attr, kind, required, tuple(choices), readonly, description)


REGISTRIES: dict[str, RegistrySpec] = {
    "treinamentos": RegistrySpec(
        "treinamentos", "Treinamentos e validações", TrainingRecord,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True),
         f("Etapa ID", "stage_id", "int"), f("Atividade ID", "activity_id", "int"), f("Título", "title", required=True),
         f("Tipo", "training_type"), f("Status", "status"), f("Agendado para", "scheduled_at", "datetime"),
         f("Concluído em", "completed_at", "datetime"), f("Responsável ID", "responsible_id", "int"),
         f("Participantes", "participants"), f("Link do treinamento", "training_url"), f("Link da gravação", "recording_url"),
         f("Link do material", "material_url"), f("Observações", "observations")), project_scoped=True,
        notes="Registros de treinamentos, validações de dados, gravações, materiais e observações."
    ),
    "recursos_projeto": RegistrySpec(
        "recursos_projeto", "Recursos e links do projeto", ProjectResource,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True),
         f("Tipo", "resource_type"), f("Título", "title", required=True), f("URL", "url"),
         f("Descrição", "description"), f("Visível para todos", "visible_to_all", "bool", choices=BOOL_CHOICES),
         f("Ordem", "display_order", "int"), f("Ativo", "active", "bool", choices=BOOL_CHOICES)), project_scoped=True,
        notes="Links de boas-vindas, base de conhecimento, gravações, manuais e recursos oficiais."
    ),

    "usuarios": RegistrySpec(
        "usuarios", "Usuários e acessos", User,
        (
            f("ID", "id", "int", readonly=True, description="Preencha somente para atualizar um usuário existente."),
            f("Usuário", "username", required=True), f("Nome completo", "full_name", required=True),
            f("E-mail", "email"), f("Perfil", "role", choices=tuple(sorted(VALID_ROLES)), required=True),
            f("Organização", "organization"), f("Ativo", "active", "bool", choices=BOOL_CHOICES),
            f("Senha temporária", "password", description="Obrigatória somente para novos usuários. Não é exportada."),
            f("Trocar senha no próximo acesso", "must_change_password", "bool", choices=BOOL_CHOICES),
            f("Administrador principal", "is_super_admin", "bool", readonly=True),
            f("Último acesso", "last_login_at", "datetime", readonly=True),
            f("Última saída", "last_logout_at", "datetime", readonly=True),
            f("Último IP", "last_login_ip", readonly=True),
            f("Falhas recentes", "failed_login_count", "int", readonly=True),
        ), unique_attrs=("username",), notes="Somente administradores podem importar usuários. Senhas nunca são exportadas."
    ),
    "projetos": RegistrySpec(
        "projetos", "Projetos", Project,
        (f("ID", "id", "int", readonly=True), f("Nome", "name", required=True), f("Cliente", "client_name", required=True),
         f("Fornecedor", "provider_name", required=True), f("Status", "status"), f("Virada prevista", "planned_go_live", "date"),
         f("Criado em", "created_at", "datetime", readonly=True)), unique_attrs=("name",)
    ),
    "modulos": RegistrySpec(
        "modulos", "Módulos", Module,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True),
         f("Nome", "name", required=True), f("Descrição", "description"), f("Peso", "weight", "float"),
         f("Ordem", "display_order", "int"), f("Prazo", "due_date", "date"),
         f("Responsável Cavaguti ID", "cavaguti_owner_id", "int"), f("Responsável Flex ID", "flex_owner_id", "int")),
        unique_attrs=("name",), project_scoped=True
    ),
    "etapas": RegistrySpec(
        "etapas", "Etapas da implantação", ImplementationStage,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True),
         f("Número", "stage_number", "int", required=True), f("Nome", "name", required=True), f("Rótulo original", "original_label"),
         f("Ordem", "display_order", "int"), f("Prazo", "due_date", "date"), f("Responsável ID", "owner_id", "int"),
         f("Observações", "notes"), f("Arquivo de origem", "source_file")), unique_attrs=("stage_number",), project_scoped=True
    ),
    "atividades": RegistrySpec(
        "atividades", "Atividades da metodologia", ImplementationActivity,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Etapa ID", "stage_id", "int", required=True),
         f("Módulo ID", "module_id", "int"), f("ID externo", "external_task_id", required=True), f("Marcador de origem", "source_flag"),
         f("Título", "title", required=True), f("Tipo", "task_type"), f("Setor", "sector"), f("Pauta", "agenda"),
         f("Ordem", "display_order", "int"), f("Aplicável", "applicable", "bool", choices=BOOL_CHOICES),
         f("Iniciada", "started", "bool", choices=BOOL_CHOICES), f("Execução concluída", "completed", "bool", choices=BOOL_CHOICES),
         f("Aprovada", "approved", "bool", choices=BOOL_CHOICES), f("Responsável Cavaguti ID", "responsible_cavaguti_id", "int"),
         f("Responsável Flex ID", "responsible_flex_id", "int"), f("Prazo", "due_date", "date"), f("Observações", "notes")),
        unique_attrs=("external_task_id",), project_scoped=True
    ),
    "tickets": RegistrySpec(
        "tickets", "Tickets Movidesk", Ticket,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Módulo ID", "module_id", "int"),
         f("Etapa ID", "stage_id", "int"), f("Atividade ID", "activity_id", "int"), f("Número", "ticket_number", required=True),
         f("Título", "title", required=True), f("Descrição", "description"), f("Status", "status"),
         f("Urgência", "urgency", choices=PRIORITIES), f("Categoria", "category"), f("Serviço", "service"),
         f("Solicitante", "requester"), f("Responsável Movidesk", "movidesk_owner"), f("Aguardando", "waiting_on"),
         f("Abertura", "opened_at", "datetime"), f("Última atualização", "updated_at", "datetime"), f("Prazo", "due_date", "date"),
         f("Bloqueia virada", "blocks_go_live", "bool", choices=BOOL_CHOICES), f("URL", "ticket_url"), f("Tags", "tags"),
         f("Justificativa", "justification"), f("Notas internas", "internal_notes"),
         f("Ações consolidadas", "actions_snapshot", readonly=True)), unique_attrs=("ticket_number",), project_scoped=True
    ),
    "movimentacoes_tickets": RegistrySpec(
        "movimentacoes_tickets", "Movimentações de tickets", TicketMovement,
        (f("ID", "id", "int", readonly=True), f("Ticket ID", "ticket_id", "int", required=True), f("Data", "movement_date", "datetime", required=True),
         f("Autor", "author"), f("Organização", "organization"), f("Tipo", "movement_type"), f("Descrição", "description", required=True),
         f("Status após", "status_after"), f("Aguardando após", "waiting_on_after"), f("Evidência URL", "evidence_url"),
         f("Origem", "source_origin", readonly=True), f("Hash de origem", "source_hash", readonly=True)),
    ),
    "validacoes_dados": RegistrySpec(
        "validacoes_dados", "Validações de dados", DataValidationRecord,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Tipo de entidade", "entity_type", required=True),
         f("Identificador", "record_identifier", required=True), f("Descrição", "description"), f("Status", "status"),
         f("Responsável ID", "assigned_to_id", "int"), f("Problemas encontrados", "found_issues", "int"), f("Notas", "notes")),
        unique_attrs=("entity_type", "record_identifier"), project_scoped=True
    ),
    "lotes_importacao": RegistrySpec(
        "lotes_importacao", "Lotes de importação do ERP", ImportBatch,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Entidade", "entity_type", required=True),
         f("Arquivo", "file_name"), f("Registros origem", "source_count", "int"), f("Importados", "imported_count", "int"),
         f("Erros", "error_count", "int"), f("Status", "status"), f("Responsável ID", "responsible_id", "int"),
         f("Início", "started_at", "datetime"), f("Conclusão", "finished_at", "datetime"), f("Notas", "notes")), project_scoped=True
    ),
    "tarefas": RegistrySpec(
        "tarefas", "Tarefas", Task,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Módulo ID", "module_id", "int"),
         f("Título", "title", required=True), f("Descrição", "description"), f("Status", "status", choices=STATUS_TASK),
         f("Prioridade", "priority", choices=PRIORITIES), f("Impacto", "impact", choices=IMPACTS), f("Responsável ID", "responsible_id", "int"),
         f("Prazo", "due_date", "date"), f("Bloqueia virada", "blocks_go_live", "bool", choices=BOOL_CHOICES),
         f("Assumida em", "claimed_at", "datetime", readonly=True), f("Concluída em", "completed_at", "datetime", readonly=True)), project_scoped=True
    ),
    "historico_tarefas": RegistrySpec(
        "historico_tarefas", "Histórico de status das tarefas", TaskStatusHistory,
        (f("ID", "id", "int", readonly=True), f("Tarefa ID", "task_id", "int", required=True), f("Status anterior", "old_status"),
         f("Novo status", "new_status", required=True), f("Comentário", "comment"), f("Alterado por ID", "changed_by_id", "int"),
         f("Alterado em", "changed_at", "datetime")), export_only=True
    ),
    "pendencias": RegistrySpec(
        "pendencias", "Pendências", PendingItem,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Módulo ID", "module_id", "int"),
         f("Título", "title", required=True), f("Descrição", "description"), f("Status", "status"), f("Prioridade", "priority", choices=PRIORITIES),
         f("Impacto", "impact", choices=IMPACTS), f("Classificação", "classification"), f("Responsável ID", "responsible_id", "int"),
         f("Prazo", "due_date", "date"), f("Bloqueia virada", "blocks_go_live", "bool", choices=BOOL_CHOICES)), project_scoped=True
    ),
    "decisoes": RegistrySpec(
        "decisoes", "Registro de decisões", DecisionRecord,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Módulo ID", "module_id", "int"),
         f("Título", "title", required=True), f("Decisão", "decision", required=True), f("Motivo", "reason"), f("Impacto", "impact", choices=IMPACTS),
         f("Decidido por ID", "decided_by_id", "int"), f("Data", "decision_date", "date"), f("Status", "status")), project_scoped=True
    ),
    "dependencias": RegistrySpec(
        "dependencias", "Matriz de dependências", Dependency,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True),
         f("Módulo predecessor ID", "predecessor_module_id", "int", required=True), f("Módulo sucessor ID", "successor_module_id", "int", required=True),
         f("Descrição", "description"), f("Crítica", "is_critical", "bool", choices=BOOL_CHOICES)), project_scoped=True
    ),
    "checklists": RegistrySpec(
        "checklists", "Itens de checklist", ValidationItem,
        (f("ID", "id", "int", readonly=True), f("Módulo ID", "module_id", "int", required=True), f("Categoria", "category"),
         f("Título", "title", required=True), f("Descrição", "description"), f("Obrigatório", "required", "bool", choices=BOOL_CHOICES),
         f("Concluído", "completed", "bool", choices=BOOL_CHOICES), f("Responsável ID", "responsible_user_id", "int"),
         f("Concluído em", "completed_at", "datetime"), f("Evidência", "evidence"))
    ),
    "criterios_aprovacao": RegistrySpec(
        "criterios_aprovacao", "Critérios de aprovação", ApprovalCriterion,
        (f("ID", "id", "int", readonly=True), f("Módulo ID", "module_id", "int", required=True), f("Título", "title", required=True),
         f("Descrição", "description"), f("Meta", "target"), f("Obrigatório", "required", "bool", choices=BOOL_CHOICES),
         f("Atendido", "completed", "bool", choices=BOOL_CHOICES), f("Aprovador ID", "approver_id", "int"), f("Evidência", "evidence"))
    ),
    "crm": RegistrySpec(
        "crm", "CRM de registros, perguntas e observações", CRMInteraction,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Tipo da entidade", "entity_type", required=True),
         f("ID da entidade", "entity_id", "int", required=True), f("Tipo de interação", "interaction_type", choices=("OBSERVACAO", "PERGUNTA", "RESPOSTA", "EVIDENCIA")),
         f("Assunto", "subject"), f("Conteúdo", "content", required=True), f("Status", "status"), f("Interação pai ID", "parent_id", "int"),
         f("Responsável ID", "assigned_to_id", "int"), f("Criado por ID", "created_by_id", "int", readonly=True), f("Criado em", "created_at", "datetime", readonly=True)),
        project_scoped=True
    ),
    "acessos": RegistrySpec(
        "acessos", "Acessos e tentativas de login", AccessLog,
        (f("ID", "id", "int", readonly=True), f("Usuário ID", "user_id", "int", readonly=True),
         f("Usuário informado", "username_attempted", readonly=True), f("Evento", "event_type", readonly=True),
         f("Sucesso", "success", "bool", readonly=True), f("IP", "ip_address", readonly=True),
         f("Navegador", "user_agent", readonly=True), f("Detalhes", "details", readonly=True),
         f("Data", "created_at", "datetime", readonly=True)), export_only=True
    ),
    "auditoria_aplicacao": RegistrySpec(
        "auditoria_aplicacao", "Auditoria da aplicação", AuditLog,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Usuário ID", "user_id", "int", readonly=True),
         f("Ação", "action", readonly=True), f("Tipo de entidade", "entity_type", readonly=True), f("ID da entidade", "entity_id", "int", readonly=True),
         f("Descrição", "description", readonly=True), f("Antes JSON", "before_json", readonly=True), f("Depois JSON", "after_json", readonly=True),
         f("IP", "ip_address", readonly=True), f("Navegador", "user_agent", readonly=True), f("Data", "created_at", "datetime", readonly=True)), export_only=True
    ),
    "auditoria_banco": RegistrySpec(
        "auditoria_banco", "Auditoria direta do SQL Server", DatabaseChangeAudit,
        (f("ID", "id", "int", readonly=True), f("Tabela", "table_name", readonly=True), f("Operação", "operation", readonly=True),
         f("Login SQL", "login_name", readonly=True), f("Máquina", "host_name", readonly=True), f("Aplicação", "app_name", readonly=True),
         f("Data", "changed_at", "datetime", readonly=True), f("Inseridos JSON", "inserted_json", readonly=True), f("Excluídos JSON", "deleted_json", readonly=True)), export_only=True
    ),
    "historico_importacoes": RegistrySpec(
        "historico_importacoes", "Histórico de importações em massa", ImportJob,
        (f("ID", "id", "int", readonly=True), f("Projeto ID", "project_id", "int", readonly=True), f("Cadastro", "registry", readonly=True),
         f("Arquivo", "file_name", readonly=True), f("Formato", "file_format", readonly=True), f("Modo", "mode", readonly=True),
         f("Status", "status", readonly=True), f("Linhas", "rows_read", "int", readonly=True), f("Criados", "created_count", "int", readonly=True),
         f("Atualizados", "updated_count", "int", readonly=True), f("Ignorados", "skipped_count", "int", readonly=True),
         f("Erros", "error_count", "int", readonly=True), f("Detalhes", "error_details", readonly=True), f("Início", "started_at", "datetime", readonly=True),
         f("Fim", "finished_at", "datetime", readonly=True)), export_only=True
    ),
}


def get_registry(key: str) -> RegistrySpec:
    if key not in REGISTRIES:
        raise KeyError("Cadastro não encontrado")
    return REGISTRIES[key]


def count_registry(db: Session, spec: RegistrySpec, project_id: Optional[int]) -> int:
    query = select(func.count()).select_from(spec.model)
    if spec.project_scoped and hasattr(spec.model, "project_id") and project_id:
        query = query.where(spec.model.project_id == project_id)
    return int(db.scalar(query) or 0)


def _serialize(value: Any) -> Any:
    if isinstance(value, bool):
        return "Sim" if value else "Não"
    if isinstance(value, (date, datetime)):
        return value
    return value


def _records(db: Session, spec: RegistrySpec, project_id: Optional[int]):
    query = select(spec.model)
    if spec.project_scoped and hasattr(spec.model, "project_id") and project_id:
        query = query.where(spec.model.project_id == project_id)
    if hasattr(spec.model, spec.order_attr):
        query = query.order_by(getattr(spec.model, spec.order_attr))
    return db.scalars(query).all()


def export_registry_xlsx(db: Session, spec: RegistrySpec, project_id: Optional[int]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = spec.label[:31]
    fields = [item for item in spec.fields if item.attr != "password"]
    headers = [item.header for item in fields]
    ws.append(headers)
    header_fill = PatternFill("solid", fgColor="175C8C")
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for obj in _records(db, spec, project_id):
        ws.append([_serialize(getattr(obj, item.attr, "")) for item in fields])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    for index, item in enumerate(fields, start=1):
        width = min(55, max(12, len(item.header) + 3))
        ws.column_dimensions[ws.cell(1, index).column_letter].width = width
        if item.kind == "date":
            for cell in ws.iter_cols(min_col=index, max_col=index, min_row=2):
                for current in cell:
                    current.number_format = "dd/mm/yyyy"
        elif item.kind == "datetime":
            for cell in ws.iter_cols(min_col=index, max_col=index, min_row=2):
                for current in cell:
                    current.number_format = "dd/mm/yyyy hh:mm"
    info = wb.create_sheet("Instruções")
    info.append(["Cadastro", spec.label])
    info.append(["Chave técnica", spec.key])
    info.append(["Importação permitida", "Não" if spec.export_only else "Sim, somente por administrador"])
    info.append(["Observações", spec.notes or "Campos ID servem para atualização. Deixe em branco ao criar novos registros."])
    info.append([])
    info.append(["Coluna", "Tipo", "Obrigatória", "Valores permitidos", "Descrição"])
    for item in spec.fields:
        info.append([item.header, item.kind, "Sim" if item.required else "Não", ", ".join(item.choices), item.description])
    info.column_dimensions["A"].width = 34
    info.column_dimensions["B"].width = 18
    info.column_dimensions["C"].width = 14
    info.column_dimensions["D"].width = 44
    info.column_dimensions["E"].width = 70
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def template_registry_xlsx(spec: RegistrySpec) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Dados"
    ws.append([item.header for item in spec.fields])
    header_fill = PatternFill("solid", fgColor="175C8C")
    for idx, item in enumerate(spec.fields, start=1):
        cell = ws.cell(1, idx)
        cell.fill = header_fill
        cell.font = Font(color="FFFFFF", bold=True)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        if item.description:
            cell.comment = Comment(item.description, "Centro de Controle")
        ws.column_dimensions[cell.column_letter].width = min(45, max(14, len(item.header) + 3))
        if item.choices:
            quoted = '"' + ",".join(item.choices) + '"'
            validation = DataValidation(type="list", formula1=quoted, allow_blank=not item.required)
            ws.add_data_validation(validation)
            validation.add(f"{cell.column_letter}2:{cell.column_letter}5000")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{ws.cell(1, len(spec.fields)).column_letter}1"
    info = wb.create_sheet("Instruções")
    info.append(["MODELO DE IMPORTAÇÃO", spec.label])
    info.append(["Como usar", "Preencha a aba Dados. Não altere os títulos das colunas. Salve em XLSX e importe no portal."])
    info.append(["Modo", "UPSERT: com ID/chave existente atualiza; sem correspondência cria."])
    info.append(["Atenção", "IDs são usados para relacionamentos. Consulte as exportações dos cadastros relacionados."])
    info.append(["Observações", spec.notes])
    info.append([])
    info.append(["Coluna", "Tipo", "Obrigatória", "Somente leitura", "Valores permitidos", "Descrição"])
    for item in spec.fields:
        info.append([item.header, item.kind, "Sim" if item.required else "Não", "Sim" if item.readonly else "Não", ", ".join(item.choices), item.description])
    for column, width in {"A": 34, "B": 18, "C": 14, "D": 16, "E": 50, "F": 70}.items():
        info.column_dimensions[column].width = width
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_registry_csv(db: Session, spec: RegistrySpec, project_id: Optional[int]) -> bytes:
    output = io.StringIO(newline="")
    fields = [item for item in spec.fields if item.attr != "password"]
    writer = csv.writer(output, delimiter=";", quoting=csv.QUOTE_MINIMAL)
    writer.writerow([item.header for item in fields])
    for obj in _records(db, spec, project_id):
        row = []
        for item in fields:
            value = getattr(obj, item.attr, "")
            if isinstance(value, datetime):
                value = value.strftime("%d/%m/%Y %H:%M")
            elif isinstance(value, date):
                value = value.strftime("%d/%m/%Y")
            elif isinstance(value, bool):
                value = "Sim" if value else "Não"
            row.append(value)
        writer.writerow(row)
    return ("\ufeff" + output.getvalue()).encode("utf-8")


def _parse_bool(value: Any) -> Optional[bool]:
    if value in (None, ""):
        return None
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "sim", "s", "true", "verdadeiro", "yes", "x"}


def _parse_date(value: Any) -> Optional[date]:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    raise ValueError(f"Data inválida: {text}")


def _parse_datetime(value: Any) -> Optional[datetime]:
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    text = str(value).strip()
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%d/%m/%Y"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    raise ValueError(f"Data/hora inválida: {text}")


def _convert(value: Any, field_spec: FieldSpec) -> Any:
    if value in (None, ""):
        return None
    if field_spec.kind == "str":
        result = str(value).strip()
    elif field_spec.kind == "int":
        result = int(float(value))
    elif field_spec.kind == "float":
        result = float(str(value).replace(",", "."))
    elif field_spec.kind == "bool":
        result = _parse_bool(value)
    elif field_spec.kind == "date":
        result = _parse_date(value)
    elif field_spec.kind == "datetime":
        result = _parse_datetime(value)
    else:
        result = value
    if field_spec.choices and result not in field_spec.choices and str(result) not in field_spec.choices:
        if field_spec.kind == "bool":
            return result
        raise ValueError(f"Valor '{result}' não permitido em {field_spec.header}")
    return result


def _read_rows(content: bytes, filename: str) -> list[dict[str, Any]]:
    if filename.lower().endswith(".csv"):
        text = content.decode("utf-8-sig")
        sample = text[:4096]
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=";,\t,")
        except csv.Error:
            dialect = csv.excel
            dialect.delimiter = ";"
        return list(csv.DictReader(io.StringIO(text), dialect=dialect))
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    ws = workbook["Dados"] if "Dados" in workbook.sheetnames else workbook[workbook.sheetnames[0]]
    rows = ws.iter_rows(values_only=True)
    headers = [str(value).strip() if value is not None else "" for value in next(rows, [])]
    return [dict(zip(headers, values)) for values in rows if any(value not in (None, "") for value in values)]


def _find_existing(db: Session, spec: RegistrySpec, converted: dict[str, Any], project_id: Optional[int]):
    record_id = converted.get("id")
    if record_id:
        return db.get(spec.model, record_id)
    filters = []
    for attr in spec.unique_attrs:
        if converted.get(attr) in (None, ""):
            return None
        filters.append(getattr(spec.model, attr) == converted[attr])
    if spec.project_scoped and hasattr(spec.model, "project_id") and project_id:
        filters.append(spec.model.project_id == project_id)
    if not filters:
        return None
    return db.scalar(select(spec.model).where(*filters))


def import_registry_file(
    db: Session,
    *,
    spec: RegistrySpec,
    content: bytes,
    filename: str,
    project_id: Optional[int],
    user: User,
    request=None,
) -> dict[str, Any]:
    if spec.export_only:
        raise ValueError("Este cadastro é somente para exportação.")
    rows = _read_rows(content, filename)
    if spec.model is User and not is_super_admin(user):
        raise ValueError("Somente o administrador principal pode importar usuários.")
    field_by_header = {item.header.strip().lower(): item for item in spec.fields}
    job = ImportJob(
        project_id=project_id,
        registry=spec.key,
        file_name=filename,
        file_format="CSV" if filename.lower().endswith(".csv") else "XLSX",
        status="PROCESSANDO",
        rows_read=len(rows),
        created_by_id=user.id,
    )
    db.add(job)
    db.flush()
    created = updated = skipped = 0
    errors: list[str] = []

    for row_number, raw in enumerate(rows, start=2):
        try:
            converted: dict[str, Any] = {}
            for header, value in raw.items():
                field_spec = field_by_header.get(str(header or "").strip().lower())
                if not field_spec or field_spec.readonly and field_spec.attr != "id":
                    continue
                converted[field_spec.attr] = _convert(value, field_spec)
            if spec.project_scoped and hasattr(spec.model, "project_id") and project_id:
                converted["project_id"] = project_id
            for field_spec in spec.fields:
                if field_spec.required and converted.get(field_spec.attr) in (None, ""):
                    raise ValueError(f"Campo obrigatório ausente: {field_spec.header}")
            if spec.model is User:
                if converted.get("role") == ROLE_ADMIN and not is_super_admin(user):
                    raise ValueError("Somente o administrador principal pode criar administradores")
                # A planilha nunca pode promover alguém a administrador principal.
                converted.pop("is_super_admin", None)

            with db.begin_nested():
                existing = _find_existing(db, spec, converted, project_id)
                before = model_snapshot(existing) if existing else {}
                password = converted.pop("password", None)
                converted.pop("id", None)
                if existing:
                    obj = existing
                    if isinstance(obj, User):
                        if obj.is_super_admin and obj.id != user.id:
                            raise ValueError("O administrador principal não pode ser alterado por importação")
                        if obj.role == ROLE_ADMIN and not is_super_admin(user):
                            raise ValueError("Somente o administrador principal pode alterar administradores")
                    for attr, value in converted.items():
                        if value is not None and hasattr(obj, attr):
                            setattr(obj, attr, value)
                    if isinstance(obj, User) and password:
                        validate_password_strength(str(password))
                        obj.password_hash = hash_password(str(password))
                    updated += 1
                    action = "IMPORT_UPDATE"
                else:
                    if spec.model is User:
                        if not password:
                            raise ValueError("Senha temporária obrigatória para novo usuário")
                        validate_password_strength(str(password))
                        converted["password_hash"] = hash_password(str(password))
                        converted["is_super_admin"] = False
                        converted.setdefault("created_by_id", user.id)
                    if spec.model in {Task, Ticket, CRMInteraction}:
                        converted.setdefault("created_by_id", user.id)
                    obj = spec.model(**{k: v for k, v in converted.items() if hasattr(spec.model, k)})
                    db.add(obj)
                    db.flush()
                    created += 1
                    action = "IMPORT_CREATE"
                db.flush()
                log_event(
                    db,
                    action=action,
                    entity_type=spec.key,
                    entity_id=getattr(obj, "id", None),
                    description=f"Importação em massa: {filename}",
                    user=user,
                    request=request,
                    project_id=project_id,
                    before=before,
                    after=obj,
                )
        except Exception as exc:
            skipped += 1
            errors.append(f"Linha {row_number}: {exc}")

    job.created_count = created
    job.updated_count = updated
    job.skipped_count = skipped
    job.error_count = len(errors)
    job.error_details = "\n".join(errors[:500])
    job.status = "CONCLUIDO_COM_ERROS" if errors else "CONCLUIDO"
    job.finished_at = datetime.utcnow()
    log_event(
        db,
        action="IMPORT_FINISH",
        entity_type=spec.key,
        entity_id=job.id,
        description=f"{created} criado(s), {updated} atualizado(s), {len(errors)} erro(s)",
        user=user,
        request=request,
        project_id=project_id,
    )
    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors, "job_id": job.id}
