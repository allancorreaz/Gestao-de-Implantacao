from __future__ import annotations

import csv
import hashlib
import html
import io
import re
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Iterable, Optional

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import (
    ApprovalCriterion,
    Dependency,
    ImplementationActivity,
    ImplementationStage,
    ImportJob,
    Module,
    PendingItem,
    Task,
    Ticket,
    TicketMovement,
    ValidationItem,
)
from .xlsx_utils import parse_flex_model, read_xlsx_workbook

OPEN_WORK_STATUSES = {"ABERTA", "EM_ANDAMENTO", "AGUARDANDO", "BLOQUEADA"}
DONE_WORK_STATUSES = {"CONCLUIDA", "CONCLUIDO", "RESOLVIDA", "RESOLVIDO", "FECHADO", "CANCELADO"}
OPEN_TICKET_STATUSES = {
    "ABERTO",
    "EM_ATENDIMENTO",
    "AGUARDANDO_FLEX",
    "AGUARDANDO_CAVAGUTI",
    "PENDENTE",
    "REABERTO",
}
DONE_TICKET_STATUSES = {"RESOLVIDO", "FECHADO", "CANCELADO"}


def normalize_text(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = "".join(char for char in unicodedata.normalize("NFD", text) if unicodedata.category(char) != "Mn")
    return re.sub(r"\s+", " ", text)


def parse_bool(value: Any) -> bool:
    return normalize_text(value) in {"1", "sim", "s", "true", "verdadeiro", "x", "yes"}


def parse_date_value(value: Any) -> Optional[date]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def parse_datetime_value(value: Any) -> Optional[datetime]:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    text = str(value).strip()
    for fmt in (
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M",
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
    ):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None


def infer_module(db: Session, project_id: int, *texts: str) -> Optional[Module]:
    modules = db.scalars(select(Module).where(Module.project_id == project_id)).all()
    combined = normalize_text(" ".join(texts))
    rules = [
        ("Serviços e Frota", ["servico", "ordem de servico", "os ", "frota", "veiculo", "motorista"]),
        ("Devolução e Garantia", ["rma", "garantia", "devolucao", "carcaca", "monobloco"]),
        ("Formação de Preço", ["formacao de preco", "preco de venda", "markup", "margem", "tabela de preco", "custo"]),
        ("Gestão Financeira", ["financeiro", "contas a pagar", "contas a receber", "credito", "cobranca", "caixa", "boleto", "pix", "cartao"]),
        ("Gestão de Estoque", ["estoque", "wms", "inventario", "auditoria", "enderecamento", "armazenagem", "separacao"]),
        ("Compras e Abastecimento", ["compras", "compra", "fornecedor", "abastecimento", "cotacao", "pedido de compra", "entrada"]),
        ("Vendas e Distribuição", ["venda", "faturamento", "expedicao", "entrega", "frete", "crm", "telemarketing", "pedido de venda"]),
        ("RH e Departamento Pessoal", ["rh", "departamento pessoal", "funcionario", "colaborador", "folha", "ponto"]),
        ("Importação e Validação de Dados", ["cadastro", "produto", "cliente", "contato", "importar dados", "tributacao"]),
    ]
    by_name = {module.name: module for module in modules}
    for module_name, keywords in rules:
        if any(keyword in combined for keyword in keywords):
            return by_name.get(module_name)
    return by_name.get("Importação e Validação de Dados")


def import_methodology(
    db: Session,
    project_id: int,
    content: bytes,
    filename: str = "MODELO_IMPLANTACAO.xlsx",
    replace: bool = False,
) -> dict[str, int]:
    stages_data, activities_data = parse_flex_model(content)
    if replace:
        db.execute(delete(ImplementationActivity).where(ImplementationActivity.project_id == project_id))
        db.execute(delete(ImplementationStage).where(ImplementationStage.project_id == project_id))
        db.flush()

    existing_stages = {
        stage.stage_number: stage
        for stage in db.scalars(select(ImplementationStage).where(ImplementationStage.project_id == project_id)).all()
    }
    created_stages = 0
    updated_stages = 0
    for row in stages_data:
        stage = existing_stages.get(row["stage_number"])
        if stage is None:
            stage = ImplementationStage(project_id=project_id, source_file=filename, **row)
            db.add(stage)
            db.flush()
            existing_stages[row["stage_number"]] = stage
            created_stages += 1
        else:
            stage.name = row["name"]
            stage.original_label = row["original_label"]
            stage.display_order = row["display_order"]
            stage.source_file = filename
            stage.imported_at = datetime.utcnow()
            updated_stages += 1

    existing_activities = {
        activity.external_task_id: activity
        for activity in db.scalars(select(ImplementationActivity).where(ImplementationActivity.project_id == project_id)).all()
    }
    created_activities = 0
    updated_activities = 0
    for row in activities_data:
        stage = existing_stages.get(row["stage_number"])
        if stage is None:
            continue
        module = infer_module(db, project_id, row["sector"], row["title"], row["task_type"], row["agenda"])
        activity = existing_activities.get(row["external_task_id"])
        if activity is None:
            activity = ImplementationActivity(
                project_id=project_id,
                stage_id=stage.id,
                module_id=module.id if module else None,
                external_task_id=row["external_task_id"],
                source_flag=row["source_flag"],
                title=row["title"],
                task_type=row["task_type"],
                sector=row["sector"],
                agenda=row["agenda"],
                display_order=row["display_order"],
            )
            db.add(activity)
            existing_activities[row["external_task_id"]] = activity
            created_activities += 1
        else:
            activity.stage_id = stage.id
            activity.module_id = module.id if module else activity.module_id
            activity.source_flag = row["source_flag"]
            activity.title = row["title"]
            activity.task_type = row["task_type"]
            activity.sector = row["sector"]
            activity.agenda = row["agenda"]
            activity.display_order = row["display_order"]
            updated_activities += 1
    db.commit()
    return {
        "stages_created": created_stages,
        "stages_updated": updated_stages,
        "activities_created": created_activities,
        "activities_updated": updated_activities,
        "stages_total": len(stages_data),
        "activities_total": len(activities_data),
    }


def activity_status(activity: ImplementationActivity, linked_tickets: Iterable[Ticket] = ()) -> str:
    if not activity.applicable:
        return "NAO_APLICAVEL"
    tickets = list(linked_tickets)
    if any(ticket.blocks_go_live and ticket.status in OPEN_TICKET_STATUSES for ticket in tickets):
        return "BLOQUEADO"
    if activity.approved:
        return "CONCLUIDO"
    if activity.completed:
        return "AGUARDANDO_APROVACAO"
    if activity.started or tickets:
        return "EM_ANDAMENTO"
    return "NAO_INICIADO"


def activity_progress(activity: ImplementationActivity, linked_tickets: Iterable[Ticket] = ()) -> int:
    status = activity_status(activity, linked_tickets)
    if status == "CONCLUIDO":
        return 100
    if status == "AGUARDANDO_APROVACAO":
        return 90
    if status == "EM_ANDAMENTO":
        return 50
    if status == "BLOQUEADO":
        return 40 if activity.started or activity.completed else 20
    return 0


def stage_metrics_bulk(db: Session, project_id: int) -> list[dict[str, Any]]:
    stages = db.scalars(
        select(ImplementationStage)
        .where(ImplementationStage.project_id == project_id)
        .order_by(ImplementationStage.display_order, ImplementationStage.stage_number)
    ).all()
    activities = db.scalars(
        select(ImplementationActivity)
        .where(ImplementationActivity.project_id == project_id)
        .order_by(ImplementationActivity.display_order)
    ).all()
    tickets = db.scalars(select(Ticket).where(Ticket.project_id == project_id)).all()
    activities_by_stage: dict[int, list[ImplementationActivity]] = defaultdict(list)
    tickets_by_activity: dict[int, list[Ticket]] = defaultdict(list)
    tickets_by_stage: dict[int, list[Ticket]] = defaultdict(list)
    for activity in activities:
        activities_by_stage[activity.stage_id].append(activity)
    for ticket in tickets:
        if ticket.activity_id:
            tickets_by_activity[ticket.activity_id].append(ticket)
        if ticket.stage_id:
            tickets_by_stage[ticket.stage_id].append(ticket)

    result = []
    for stage in stages:
        stage_activities = activities_by_stage.get(stage.id, [])
        applicable = [activity for activity in stage_activities if activity.applicable]
        statuses = [activity_status(activity, tickets_by_activity.get(activity.id, [])) for activity in applicable]
        progress_values = [activity_progress(activity, tickets_by_activity.get(activity.id, [])) for activity in applicable]
        open_blocking_tickets = [
            ticket for ticket in tickets_by_stage.get(stage.id, [])
            if ticket.blocks_go_live and ticket.status in OPEN_TICKET_STATUSES
        ]
        if not applicable:
            status = "NAO_APLICAVEL"
            progress = 0
        elif open_blocking_tickets or "BLOQUEADO" in statuses:
            status = "BLOQUEADO"
            progress = round(sum(progress_values) / len(progress_values))
        elif statuses and all(item == "CONCLUIDO" for item in statuses):
            status = "CONCLUIDO"
            progress = 100
        elif statuses and all(item in {"CONCLUIDO", "AGUARDANDO_APROVACAO"} for item in statuses):
            status = "AGUARDANDO_APROVACAO"
            progress = round(sum(progress_values) / len(progress_values))
        elif any(item != "NAO_INICIADO" for item in statuses):
            status = "EM_ANDAMENTO"
            progress = round(sum(progress_values) / len(progress_values))
        else:
            status = "NAO_INICIADO"
            progress = 0
        counts = Counter(statuses)
        result.append({
            "stage": stage,
            "status": status,
            "progress": progress,
            "activity_count": len(stage_activities),
            "applicable_count": len(applicable),
            "completed_count": counts["CONCLUIDO"],
            "awaiting_count": counts["AGUARDANDO_APROVACAO"],
            "in_progress_count": counts["EM_ANDAMENTO"],
            "blocked_count": counts["BLOQUEADO"],
            "not_started_count": counts["NAO_INICIADO"],
            "not_applicable_count": len(stage_activities) - len(applicable),
            "tickets_open": sum(1 for ticket in tickets_by_stage.get(stage.id, []) if ticket.status in OPEN_TICKET_STATUSES),
            "blocking_tickets": len(open_blocking_tickets),
        })
    return result


def module_metrics_bulk(db: Session, project_id: int) -> list[dict[str, Any]]:
    modules = db.scalars(select(Module).where(Module.project_id == project_id).order_by(Module.display_order)).all()
    validations = db.scalars(select(ValidationItem).join(Module).where(Module.project_id == project_id)).all()
    criteria = db.scalars(select(ApprovalCriterion).join(Module).where(Module.project_id == project_id)).all()
    tasks = db.scalars(select(Task).where(Task.project_id == project_id)).all()
    pendencies = db.scalars(select(PendingItem).where(PendingItem.project_id == project_id)).all()
    tickets = db.scalars(select(Ticket).where(Ticket.project_id == project_id)).all()
    dependencies = db.scalars(select(Dependency).where(Dependency.project_id == project_id, Dependency.is_critical == True)).all()

    validations_by_module: dict[int, list[ValidationItem]] = defaultdict(list)
    criteria_by_module: dict[int, list[ApprovalCriterion]] = defaultdict(list)
    tasks_by_module: dict[int, list[Task]] = defaultdict(list)
    pendencies_by_module: dict[int, list[PendingItem]] = defaultdict(list)
    tickets_by_module: dict[int, list[Ticket]] = defaultdict(list)
    for item in validations:
        validations_by_module[item.module_id].append(item)
    for item in criteria:
        criteria_by_module[item.module_id].append(item)
    for item in tasks:
        if item.module_id:
            tasks_by_module[item.module_id].append(item)
    for item in pendencies:
        if item.module_id:
            pendencies_by_module[item.module_id].append(item)
    for item in tickets:
        if item.module_id:
            tickets_by_module[item.module_id].append(item)

    rows = []
    by_id: dict[int, dict[str, Any]] = {}
    for module in modules:
        required_validations = [item for item in validations_by_module[module.id] if item.required]
        required_criteria = [item for item in criteria_by_module[module.id] if item.required]
        validation_score = (
            sum(1 for item in required_validations if item.completed) / len(required_validations)
            if required_validations else 0
        )
        criteria_score = (
            sum(1 for item in required_criteria if item.completed) / len(required_criteria)
            if required_criteria else 0
        )
        progress = round((validation_score * 0.65 + criteria_score * 0.35) * 100)
        blockers = [item for item in tasks_by_module[module.id] if item.blocks_go_live and item.status in OPEN_WORK_STATUSES]
        blockers += [item for item in pendencies_by_module[module.id] if item.blocks_go_live and item.status in OPEN_WORK_STATUSES]
        blockers += [item for item in tickets_by_module[module.id] if item.blocks_go_live and item.status in OPEN_TICKET_STATUSES]
        all_validations = bool(required_validations) and all(item.completed for item in required_validations)
        all_criteria = bool(required_criteria) and all(item.completed for item in required_criteria)
        has_activity = any(item.completed for item in required_validations + required_criteria)
        has_activity = has_activity or bool(tasks_by_module[module.id] or pendencies_by_module[module.id] or tickets_by_module[module.id])
        if blockers:
            status = "BLOQUEADO"
        elif all_validations and all_criteria:
            status = "CONCLUIDO"
            progress = 100
        elif all_validations and required_criteria:
            status = "AGUARDANDO_APROVACAO"
        elif has_activity:
            status = "EM_ANDAMENTO"
        else:
            status = "NAO_INICIADO"
        row = {
            "module": module,
            "status": status,
            "progress": progress,
            "blockers": blockers,
            "tickets_open": sum(1 for item in tickets_by_module[module.id] if item.status in OPEN_TICKET_STATUSES),
            "validations_total": len(required_validations),
            "validations_done": sum(1 for item in required_validations if item.completed),
            "criteria_total": len(required_criteria),
            "criteria_done": sum(1 for item in required_criteria if item.completed),
        }
        rows.append(row)
        by_id[module.id] = row

    for dependency in dependencies:
        predecessor = by_id.get(dependency.predecessor_module_id)
        successor = by_id.get(dependency.successor_module_id)
        if not predecessor or not successor:
            continue
        successor_started = successor["status"] not in {"NAO_INICIADO", "NAO_APLICAVEL"}
        if predecessor["status"] != "CONCLUIDO" and successor_started and successor["status"] != "BLOQUEADO":
            successor["status"] = "BLOQUEADO_DEPENDENCIA"
    return rows


def project_progress_from_stages(stage_rows: list[dict[str, Any]]) -> int:
    official = [row for row in stage_rows if row["stage"].stage_number > 0 and row["status"] != "NAO_APLICAVEL"]
    if not official:
        return 0
    return round(sum(row["progress"] for row in official) / len(official))


def _headers_to_map(headers: list[Any]) -> dict[str, int]:
    return {normalize_text(header): index for index, header in enumerate(headers) if header not in (None, "")}


def _row_value(row: list[Any], header_map: dict[str, int], *names: str) -> Any:
    for name in names:
        idx = header_map.get(normalize_text(name))
        if idx is not None and idx < len(row):
            return row[idx]
    return None


MOVI_HEADERS = (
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
)


def _ticket_number(value: Any) -> str:
    if value in (None, ""):
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = str(value).strip()
    if text.endswith(".0") and text[:-2].isdigit():
        return text[:-2]
    return text


def _ticket_status(value: Any) -> str:
    normalized = normalize_text(value)
    if not normalized:
        return "ABERTO"
    rules = (
        (("resolvido", "solucionado", "concluido"), "RESOLVIDO"),
        (("fechado", "encerrado"), "FECHADO"),
        (("cancelado",), "CANCELADO"),
        (("reaberto",), "REABERTO"),
        (("aguardando cavaguti", "aguardando cliente", "aguardando solicitante"), "AGUARDANDO_CAVAGUTI"),
        (("aguardando flex", "aguardando suporte", "aguardando atendente"), "AGUARDANDO_FLEX"),
        (("em atendimento", "em andamento", "atendimento"), "EM_ATENDIMENTO"),
        (("parado", "pendente", "aguardando"), "PENDENTE"),
        (("novo", "aberto"), "ABERTO"),
    )
    for needles, result in rules:
        if any(needle in normalized for needle in needles):
            return result
    return re.sub(r"[^A-Z0-9]+", "_", str(value).strip().upper()).strip("_") or "ABERTO"


def _ticket_urgency(value: Any) -> str:
    normalized = normalize_text(value)
    if any(term in normalized for term in ("critica", "critico", "urgente", "muito alta")):
        return "CRITICA"
    if "alta" in normalized:
        return "ALTA"
    if "baixa" in normalized:
        return "BAIXA"
    return "MEDIA"


def _waiting_on(status: str, justification: str) -> str:
    combined = normalize_text(f"{status} {justification}")
    if status in DONE_TICKET_STATUSES:
        return "NINGUEM"
    if any(term in combined for term in ("cavaguti", "cliente", "solicitante", "retorno do cliente", "retorno cliente")):
        return "CAVAGUTI"
    if "diretoria" in combined:
        return "DIRETORIA"
    if any(term in combined for term in ("flex", "suporte", "atendente", "desenvolvimento", "consultor")):
        return "FLEX_SMART"
    if status == "AGUARDANDO_CAVAGUTI":
        return "CAVAGUTI"
    return "FLEX_SMART"


def _clean_actions(value: Any) -> str:
    """Remove HTML e normaliza quebras sem perder o conteúdo textual."""
    text = html.unescape(str(value or ""))
    text = text.replace("\xa0", " ")
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"</(?:p|div|li|tr|h\d)>", "\n", text, flags=re.IGNORECASE)
    text = re.sub(r"<[^>]+>", "", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "\n".join(line.rstrip() for line in text.split("\n"))
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


_ACTION_DATE_TEXT = (
    r"\d{1,2}/\d{1,2}/\d{2,4}(?:\s+(?:às\s+)?\d{1,2}:\d{2}(?::\d{2})?)?|"
    r"\d{4}-\d{2}-\d{2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?"
)
_ACTION_DATE = re.compile(rf"(?P<date>{_ACTION_DATE_TEXT})", re.IGNORECASE)
_ACTION_MARKER = re.compile(
    rf"(?P<number>\d+)\s*-\s*A[cç][aã]o\s+criada\s+por\s+"
    rf"(?P<author>.{{1,180}}?)\s+em\s+(?P<date>{_ACTION_DATE_TEXT})",
    re.IGNORECASE,
)
_NESTED_PUBLIC_ACTION = re.compile(
    rf"(?P<author>[A-ZÁÉÍÓÚÇ][A-Za-zÀ-ÿ' .-]{{2,100}}?)"
    rf"(?P<date>\d{{1,2}}/\d{{1,2}}/\d{{2,4}}(?:\s+\d{{1,2}}:\d{{2}}(?::\d{{2}})?)?)"
    rf"\s*A[cç][aã]o\s+p[úu]blica\s*(?P<number>\d+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ParsedMovideskAction:
    action_number: str
    author: str
    movement_date: Optional[datetime]
    description: str
    organization: str


def _parse_action_date(text: str) -> Optional[datetime]:
    match = _ACTION_DATE.search(text[:240])
    if not match:
        return None
    raw = re.sub(r"\s+às\s+", " ", match.group("date"), flags=re.IGNORECASE)
    return parse_datetime_value(raw)


def _format_movement_body(value: Any) -> str:
    """Reconstrói parágrafos legíveis a partir do texto compacto do Excel.

    O relatório Movidesk exporta o conteúdo sem as quebras visuais originais.
    A rotina preserva todo o texto, mas reinsere quebras em saudações, frases,
    assinaturas, links e rótulos conhecidos. Nenhum trecho é descartado.
    """
    text = _clean_actions(value)
    text = re.sub(r"(?:[-=_]{10,})+", "\n", text).strip(" \n-_=")
    if not text:
        return ""

    # Frases claramente encerradas que foram coladas sem espaço pelo Excel.
    text = re.sub(r"(?<=[.!?])(?=[A-ZÁÉÍÓÚÇ])", "\n\n", text)

    # Saudações e iniciadores frequentes que chegam concatenados.
    starters = (
        "Conforme", "Segue", "Solicitamos", "Permanecemos", "Reforçamos",
        "Abaixo", "Após", "Durante", "Caso", "Tanto", "Também", "Vale ressaltar",
        "Prezado", "Prezados", "Olá", "Ola", "Bom dia", "Boa tarde", "Boa noite",
        "Data de Início Prevista:", "Data Prevista de Conclusão:", "Link da Reunião:",
        "Link da videochamada:", "Fuso horário:", "Como participar do Google Meet",
        "Outros números de telefone:", "Atenciosamente", "Att,", "Att.",
    )
    starter_pattern = "|".join(sorted((re.escape(item) for item in starters), key=len, reverse=True))
    text = re.sub(
        rf"(?<=[a-záéíóúç0-9)])(?=(?:{starter_pattern}))",
        "\n\n",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(
        r"^(?i:Bom dia|Boa tarde|Boa noite|Olá|Ola)([!,. :;-]*)(?=[A-ZÁÉÍÓÚÇ])",
        lambda match: match.group(0) + "\n\n",
        text,
    )

    # Assinaturas, empresas e telefone em linhas próprias.
    text = re.sub(
        r"\b(Atenciosamente|Att\.?)\s*,?\s*(?=[A-ZÁÉÍÓÚÇ])",
        lambda match: match.group(0).rstrip() + "\n",
        text,
        flags=re.IGNORECASE,
    )
    signature_starts = (
        r"Analista\s+de\s+", r"Cavaguti\s+Caminh", r"Finder\s+Technolog",
        r"Finder\s+Tecnologia", r"Equipe\s+Flex\s+Smart", r"\(\d{2}\)\s*\d{4,5}-\d{4}",
    )
    text = re.sub(
        rf"(?<=[A-Za-zÀ-ÿ0-9)])(?=(?:{'|'.join(signature_starts)}))",
        "\n",
        text,
        flags=re.IGNORECASE,
    )

    # Títulos recorrentes de devolutivas extensas ficam destacados em parágrafos.
    headings = (
        "Retorno de validação", "Bases de custo", "Formação do preço",
        "Lista de fornecedor", "Tabelas, quantidade e promoções",
        "Grupos de clientes", "Desconto, monitor e carteira comercial",
        "Formas de pagamento", "Governança, histórico e assuntos redirecionados",
        "Indicadores e pendências", "Permanecem pendentes:",
    )
    for heading in headings:
        text = re.sub(
            rf"(?<!^)(?={re.escape(heading)})",
            "\n\n",
            text,
            flags=re.IGNORECASE,
        )

    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _infer_action_organization(author: str, description: str) -> str:
    author_normalized = normalize_text(author)
    body_normalized = normalize_text(description)
    if author_normalized == "flex smart" or "equipe flex smart" in body_normalized:
        return "Flex Smart"
    if "cavaguti caminhoes" in body_normalized or "finder technology" in body_normalized or "finder tecnologia" in body_normalized:
        return "Cavaguti"
    return ""


def _expand_nested_public_action(action: ParsedMovideskAction) -> list[ParsedMovideskAction]:
    """Separa uma ação migrada que contém outra 'Ação pública' embutida."""
    match = _NESTED_PUBLIC_ACTION.search(action.description)
    if not match:
        return [action]

    prefix = _format_movement_body(action.description[:match.start()])
    nested_body = _format_movement_body(action.description[match.end():])
    result: list[ParsedMovideskAction] = []
    if prefix:
        result.append(ParsedMovideskAction(
            action_number=action.action_number,
            author=action.author,
            movement_date=action.movement_date,
            description=prefix,
            organization=_infer_action_organization(action.author, prefix),
        ))
    if nested_body:
        nested_author = match.group("author").strip(" .,-")
        nested_date = parse_datetime_value(match.group("date"))
        result.append(ParsedMovideskAction(
            action_number=match.group("number"),
            author=nested_author,
            movement_date=nested_date,
            description=nested_body,
            organization=_infer_action_organization(nested_author, nested_body),
        ))
    return result or [action]


def parse_movidesk_actions(value: Any) -> list[ParsedMovideskAction]:
    """Extrai número, autor, data e texto de cada ação do relatório Movidesk.

    Funciona mesmo quando todas as ações estão concatenadas na mesma célula e
    sem quebras de linha. A ordem original é preservada.
    """
    text = _clean_actions(value)
    if not text:
        return []

    matches = list(_ACTION_MARKER.finditer(text))
    if not matches:
        description = _format_movement_body(text)
        return [ParsedMovideskAction(
            action_number="",
            author="",
            movement_date=_parse_action_date(text),
            description=description,
            organization="",
        )] if description else []

    parsed: list[ParsedMovideskAction] = []
    for index, match in enumerate(matches):
        body_end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        raw_body = text[match.end():body_end]
        raw_body = re.sub(r"(?:[-=_]{10,})+\s*$", "", raw_body).strip()
        body = _format_movement_body(raw_body)
        author = match.group("author").strip(" .,-")
        action_date = parse_datetime_value(re.sub(r"\s+às\s+", " ", match.group("date"), flags=re.IGNORECASE))
        action = ParsedMovideskAction(
            action_number=match.group("number"),
            author=author,
            movement_date=action_date,
            description=body,
            organization=_infer_action_organization(author, body),
        )
        parsed.extend(_expand_nested_public_action(action))
    return parsed


def _movement_type(action: ParsedMovideskAction, index: int) -> str:
    normalized = normalize_text(action.description)
    if index == 0:
        return "ABERTURA"
    if any(term in normalized for term in ("finalizado", "finalizando", "encerrado", "cancelando este atendimento")):
        return "ENCERRAMENTO"
    if any(term in normalized for term in ("reuniao agendada", "agendado", "agendada", "google meet")):
        return "REUNIAO"
    if any(term in normalized for term in ("solicitamos", "solicito", "aguardando", "fico no aguardo")):
        return "SOLICITACAO"
    return "RESPOSTA"


def _movement_hash(
    ticket_number: str,
    description: str,
    movement_date: Optional[datetime],
    author: str = "",
    action_number: str = "",
) -> str:
    normalized = normalize_text(description)
    date_key = movement_date.isoformat(timespec="seconds") if movement_date else ""
    return hashlib.sha256(
        f"{ticket_number}|{action_number}|{normalize_text(author)}|{date_key}|{normalized}".encode("utf-8")
    ).hexdigest()

def _read_movidesk_rows(content: bytes, filename: str) -> list[dict[str, Any]]:
    if filename.lower().endswith(".csv"):
        text = content.decode("utf-8-sig")
        try:
            dialect = csv.Sniffer().sniff(text[:4096], delimiters=";,\t,")
        except csv.Error:
            dialect = csv.excel
            dialect.delimiter = ";"
        return list(csv.DictReader(io.StringIO(text), dialect=dialect))

    workbook = read_xlsx_workbook(content)
    if not workbook:
        return []
    # O modelo oficial informado pelo usuário possui apenas uma planilha.
    rows = next(iter(workbook.values()))
    header_index = next(
        (
            index
            for index, row in enumerate(rows)
            if "numero" in {normalize_text(cell) for cell in row}
            and "assunto" in {normalize_text(cell) for cell in row}
        ),
        0,
    )
    if not rows or header_index >= len(rows):
        return []
    headers = [str(cell or "").strip() for cell in rows[header_index]]
    return [
        dict(zip(headers, row))
        for row in rows[header_index + 1:]
        if any(cell not in (None, "") for cell in row)
    ]


def import_tickets_file(
    db: Session,
    project_id: int,
    content: bytes,
    filename: str,
    created_by_id: Optional[int],
) -> dict[str, int]:
    """Importa o relatório de tickets do Movidesk usando UPSERT por número.

    O número do ticket é a chave estável. Em reimportações, os dados atuais do
    ticket são atualizados e somente ações ainda não registradas são incluídas
    no histórico. Cada ação recebe um hash determinístico para evitar duplicidade.
    """
    rows = _read_movidesk_rows(content, filename)
    if not rows:
        raise ValueError("A planilha/CSV está vazia ou não possui cabeçalho reconhecido.")

    normalized_headers = {normalize_text(header) for header in rows[0].keys()}
    required_headers = {normalize_text(item) for item in MOVI_HEADERS}
    missing = sorted(required_headers - normalized_headers)
    if missing:
        raise ValueError(
            "O arquivo precisa possuir exatamente o modelo do relatório Movidesk. "
            "Colunas ausentes: " + ", ".join(missing)
        )

    job = ImportJob(
        project_id=project_id,
        registry="tickets_movidesk",
        file_name=filename,
        file_format="CSV" if filename.lower().endswith(".csv") else "XLSX",
        mode="UPSERT_POR_NUMERO",
        status="PROCESSANDO",
        rows_read=len(rows),
        created_by_id=created_by_id,
    )
    db.add(job)
    db.flush()

    existing = {
        item.ticket_number: item
        for item in db.scalars(select(Ticket).where(Ticket.project_id == project_id)).all()
    }
    created = updated = unchanged = movements_created = movements_ignored = skipped = 0
    errors: list[str] = []

    for row_number, raw in enumerate(rows, start=2):
        try:
            header_map = {normalize_text(key): value for key, value in raw.items()}
            get = lambda *names: next((header_map.get(normalize_text(name)) for name in names if normalize_text(name) in header_map), None)

            number = _ticket_number(get("Número", "Numero", "Número Ticket", "Ticket"))
            title = str(get("Assunto", "Título", "Titulo") or "").strip()
            if not number or not title:
                skipped += 1
                errors.append(f"Linha {row_number}: Número e Assunto são obrigatórios.")
                continue

            owner = str(get("Responsável", "Responsavel", "Responsável Movidesk") or "").strip()
            category = str(get("Categoria") or "").strip()
            urgency = _ticket_urgency(get("Urgência", "Urgencia", "Prioridade"))
            last_action_at = parse_datetime_value(get("Data da última ação", "Data da ultima acao", "Última atualização", "Ultima atualizacao"))
            status = _ticket_status(get("Status"))
            justification = str(get("Justificativa") or "").strip()
            description = str(get("Descrição do Ticket", "Descricao do Ticket", "Descrição", "Descricao") or "").strip()
            actions_text = _clean_actions(get("Ações", "Acoes", "Movimentações", "Movimentacoes"))
            parsed_actions = parse_movidesk_actions(actions_text)
            parsed_dates = [item.movement_date for item in parsed_actions if item.movement_date]
            first_action_at = min(parsed_dates) if parsed_dates else None
            newest_action_at = max(parsed_dates) if parsed_dates else None
            effective_updated_at = max(
                [item for item in (last_action_at, newest_action_at) if item is not None],
                default=datetime.utcnow(),
            )

            ticket = existing.get(number)
            module = infer_module(db, project_id, title, category, justification, description, actions_text)
            values = {
                "title": title,
                "description": description,
                "status": status,
                "urgency": urgency,
                "category": category,
                "movidesk_owner": owner,
                "waiting_on": _waiting_on(status, justification),
                "justification": justification,
                "module_id": module.id if module else None,
            }

            if ticket is None:
                ticket = Ticket(
                    project_id=project_id,
                    ticket_number=number,
                    requester="Cavaguti",
                    created_by_id=created_by_id,
                    opened_at=first_action_at,
                    updated_at=effective_updated_at,
                    actions_parser_version=2,
                    **values,
                )
                db.add(ticket)
                db.flush()
                existing[number] = ticket
                created += 1
            else:
                changed = False
                for key, value in values.items():
                    if value is not None and getattr(ticket, key) != value:
                        setattr(ticket, key, value)
                        changed = True
                if first_action_at and (not ticket.opened_at or first_action_at < ticket.opened_at):
                    ticket.opened_at = first_action_at
                    changed = True
                if effective_updated_at and (not ticket.updated_at or effective_updated_at > ticket.updated_at):
                    ticket.updated_at = effective_updated_at
                    changed = True
                if ticket.actions_parser_version != 2:
                    ticket.actions_parser_version = 2
                    changed = True
                if changed:
                    updated += 1
                else:
                    unchanged += 1

            # Analisa sempre o histórico completo. O hash por número da ação,
            # autor, data e conteúdo impede duplicidade em reimportações.
            for index, action in enumerate(parsed_actions):
                action_date = action.movement_date or last_action_at or datetime.utcnow()
                source_hash = _movement_hash(
                    number,
                    action.description,
                    action.movement_date,
                    action.author,
                    action.action_number,
                )
                duplicate = db.scalar(
                    select(TicketMovement.id).where(
                        TicketMovement.ticket_id == ticket.id,
                        TicketMovement.source_hash == source_hash,
                    )
                )
                if duplicate:
                    movements_ignored += 1
                    continue
                db.add(
                    TicketMovement(
                        ticket_id=ticket.id,
                        movement_date=action_date,
                        author=action.author or owner,
                        organization=action.organization,
                        movement_type=_movement_type(action, index),
                        external_action_number=action.action_number,
                        description=action.description,
                        status_after=status if index == len(parsed_actions) - 1 else "",
                        waiting_on_after=_waiting_on(status, justification) if index == len(parsed_actions) - 1 else "",
                        created_by_id=created_by_id,
                        source_hash=source_hash,
                        source_origin="MOVIDESK_EXCEL",
                    )
                )
                movements_created += 1

            if actions_text:
                ticket.actions_snapshot = actions_text
                ticket.actions_snapshot_hash = hashlib.sha256(actions_text.encode("utf-8")).hexdigest()

        except Exception as exc:
            skipped += 1
            errors.append(f"Linha {row_number}: {exc}")

    job.created_count = created
    job.updated_count = updated
    job.skipped_count = skipped + unchanged
    job.error_count = len(errors)
    job.error_details = "\n".join(errors[:500])
    job.status = "CONCLUIDO_COM_ERROS" if errors else "CONCLUIDO"
    job.finished_at = datetime.utcnow()
    db.commit()
    return {
        "tickets_created": created,
        "tickets_updated": updated,
        "tickets_unchanged": unchanged,
        "movements_created": movements_created,
        "movements_ignored": movements_ignored,
        "rows_skipped": skipped,
        "error_count": len(errors),
        "import_job_id": job.id,
    }



def rebuild_imported_ticket_history(
    db: Session,
    ticket: Ticket,
    created_by_id: Optional[int] = None,
) -> int:
    """Reconstrói somente as movimentações importadas, preservando registros manuais."""
    parsed_actions = parse_movidesk_actions(ticket.actions_snapshot)
    if not parsed_actions:
        ticket.actions_parser_version = 2
        return 0

    db.execute(
        delete(TicketMovement).where(
            TicketMovement.ticket_id == ticket.id,
            TicketMovement.source_origin.in_(("MOVIDESK_EXCEL", "MOVIDESK_REPROCESSADO")),
        )
    )
    parsed_dates = [item.movement_date for item in parsed_actions if item.movement_date]
    if parsed_dates:
        ticket.opened_at = min(parsed_dates)
        newest = max(parsed_dates)
        if not ticket.updated_at or newest > ticket.updated_at:
            ticket.updated_at = newest

    for index, action in enumerate(parsed_actions):
        action_date = action.movement_date or ticket.updated_at or datetime.utcnow()
        db.add(TicketMovement(
            ticket_id=ticket.id,
            movement_date=action_date,
            author=action.author or ticket.movidesk_owner,
            organization=action.organization,
            movement_type=_movement_type(action, index),
            external_action_number=action.action_number,
            description=action.description,
            status_after=ticket.status if index == len(parsed_actions) - 1 else "",
            waiting_on_after=ticket.waiting_on if index == len(parsed_actions) - 1 else "",
            created_by_id=created_by_id or ticket.created_by_id,
            source_hash=_movement_hash(
                ticket.ticket_number,
                action.description,
                action.movement_date,
                action.author,
                action.action_number,
            ),
            source_origin="MOVIDESK_REPROCESSADO",
        ))
    ticket.actions_parser_version = 2
    return len(parsed_actions)


def upgrade_imported_ticket_histories(db: Session) -> dict[str, int]:
    """Atualiza automaticamente históricos antigos na primeira inicialização da V5."""
    tickets = db.scalars(
        select(Ticket).where(
            Ticket.actions_snapshot != "",
            Ticket.actions_parser_version < 2,
        )
    ).all()
    rebuilt = errors = movements = 0
    for ticket in tickets:
        try:
            movements += rebuild_imported_ticket_history(db, ticket)
            rebuilt += 1
        except Exception:
            errors += 1
    db.commit()
    return {"tickets_rebuilt": rebuilt, "movements_created": movements, "errors": errors}

def import_tickets_workbook(db: Session, project_id: int, content: bytes, created_by_id: Optional[int]) -> dict[str, int]:
    """Compatibilidade com versões anteriores: importa o XLSX de uma única aba."""
    return import_tickets_file(db, project_id, content, "tickets_movidesk.xlsx", created_by_id)


