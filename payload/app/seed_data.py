from __future__ import annotations

import os
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import hash_password
from .models import (
    ApprovalCriterion,
    DataValidationRecord,
    DecisionRecord,
    Dependency,
    ImportBatch,
    Module,
    PendingItem,
    Project,
    Task,
    User,
    ValidationItem,
)


def seed_database(db: Session) -> None:
    if db.scalar(select(Project.id).limit(1)):
        return

    admin = User(
        username=os.getenv("INITIAL_ADMIN_USERNAME", os.getenv("ADMIN_USERNAME", "admin")),
        full_name=os.getenv("INITIAL_ADMIN_FULL_NAME", os.getenv("ADMIN_FULL_NAME", "Administrador da Implantação")),
        email=os.getenv("INITIAL_ADMIN_EMAIL", os.getenv("ADMIN_EMAIL", "")),
        password_hash=hash_password(os.getenv("INITIAL_ADMIN_PASSWORD", os.getenv("ADMIN_PASSWORD", "Admin@123!"))),
        role="ADMIN",
        organization="Cavaguti",
        active=True,
        must_change_password=True,
        is_super_admin=True,
    )
    db.add(admin)
    db.flush()

    project = Project(
        name="Implantação Flex Smart — Cavaguti",
        client_name="Cavaguti",
        provider_name="Flex Smart",
        status="EM_ANDAMENTO",
        planned_go_live=date.today() + timedelta(days=90),
    )
    db.add(project)
    db.flush()

    module_specs = [
        ("Importação e Validação de Dados", "Clientes, produtos, fornecedores, contatos e consistência da carga.", 1.5),
        ("Compras e Abastecimento", "Cotação, fornecedores, XML, custo de reposição, transferências e abastecimento.", 1.0),
        ("Gestão de Estoque", "WMS, endereçamento, inventário, auditoria, divergência e disponibilidade.", 1.5),
        ("Vendas e Distribuição", "Pedidos, descontos, venda perdida, venda casada, separação e entrega.", 1.2),
        ("Devolução e Garantia", "Devoluções, garantias, RMA, créditos, CNPJ antigo, bateria e monobloco.", 1.0),
        ("Gestão Financeira", "Contas a pagar/receber, crédito, conciliação, comissões e formas de pagamento.", 1.5),
        ("RH e Departamento Pessoal", "Cadastros, benefícios, ponto, folha, documentos e acessos.", 0.8),
        ("Formação de Preço", "Custos, tabelas, margem, descontos, campanhas e políticas comerciais.", 1.2),
        ("Serviços e Frota", "Frota, checklist, manutenção e integração com entrega.", 0.6),
    ]
    modules = []
    for idx, (name, desc, weight) in enumerate(module_specs, start=1):
        module = Module(
            project_id=project.id,
            name=name,
            description=desc,
            status="NAO_INICIADO",
            weight=weight,
            display_order=idx,
            due_date=None,
            cavaguti_owner_id=admin.id,
            flex_owner_id=None,
        )
        db.add(module)
        modules.append(module)
    db.flush()

    validation_map = {
        "Importação e Validação de Dados": {
            "Clientes": [
                "Nome/Razão social", "Nome fantasia", "CPF/CNPJ", "Inscrição estadual", "Endereço e CEP",
                "Cidade e UF", "Telefone", "E-mail", "Vendedor responsável", "Grupo de cliente",
                "Tabela de preço", "Condição de pagamento", "Limite de crédito", "Situação ativa/inativa",
                "Duplicidade de cadastro", "Histórico financeiro", "Contatos vinculados",
            ],
            "Produtos": [
                "Código do produto", "Descrição", "Código de barras", "Marca", "Grupo e subgrupo",
                "Unidade de compra e venda", "NCM", "CEST", "CST/tributação", "Origem do produto",
                "Fornecedor principal", "Custo da última nota", "Custo médio", "Custo de reposição",
                "Preço de venda", "Markup e margem", "Ativo para compra", "Ativo para venda",
                "Estoque mínimo e máximo", "Saldo inicial", "Localização WMS", "Garantia",
            ],
            "Fornecedores": [
                "Razão social", "CNPJ", "Inscrição estadual", "Endereço", "Contatos", "Condição de pagamento",
                "Prazo de entrega", "Lista de preço", "Produtos vinculados", "Situação ativa/inativa",
            ],
            "Contatos": [
                "Pessoa vinculada", "Nome", "Cargo/função", "Telefone", "E-mail", "Contato principal",
            ],
        },
        "Compras e Abastecimento": {
            "Processo": [
                "Cotação cadastrada", "Lista de fornecedores definida", "Importação de XML antecipada",
                "Mercadoria em trânsito bloqueada", "Horários de corte definidos", "Fluxo de venda casada validado",
            ]
        },
        "Gestão de Estoque": {
            "WMS": [
                "Layout dos depósitos validado", "Nomenclatura de endereços definida", "Picking e pulmão mapeados",
                "Endereços de avaria e garantia criados", "Inventário pré-virada definido", "Regra de liberação para venda validada",
            ]
        },
        "Vendas e Distribuição": {
            "Comercial": [
                "Motivos de venda perdida definidos", "Limites de desconto definidos", "Fluxo de aprovação validado",
                "Modalidades de entrega cadastradas", "Frete cortesia parametrizado", "Venda distribuída testada",
            ]
        },
        "Devolução e Garantia": {
            "Garantia": [
                "Tipos de processo diferenciados", "Documentos obrigatórios definidos", "Prazo de garantia parametrizado",
                "Fluxo de CNPJ antigo definido", "Estoque de garantia separado", "Carta de crédito validada",
            ]
        },
        "Gestão Financeira": {
            "Financeiro": [
                "Contas a pagar conferidas", "Contas a receber conferidas", "Títulos antigos tratados",
                "Vínculo com notas fiscais validado", "Boleto testado", "PIX testado", "Cartão testado",
                "Múltiplas formas de pagamento testadas", "Carta de crédito testada", "Comissões validadas",
            ]
        },
        "RH e Departamento Pessoal": {
            "RH/DP": [
                "Cadastros de colaboradores validados", "Responsáveis definidos", "Benefícios por unidade definidos",
                "Acessos de comissão restritos", "Integração de ponto avaliada", "Relatório para contabilidade validado",
            ]
        },
        "Formação de Preço": {
            "Preço": [
                "Base de custo definida", "Margem mínima definida", "Tabelas necessárias criadas",
                "Grupos de clientes classificados", "Limites de desconto definidos", "Atualização em cascata testada",
                "Produtos abaixo da margem identificados",
            ]
        },
        "Serviços e Frota": {
            "Frota": [
                "Escopo do módulo confirmado", "Veículos cadastrados", "Motoristas vinculados",
                "Checklist de entrada e saída validado", "Ocorrências de frota definidas",
            ]
        },
    }

    for module in modules:
        completed_counter = 0
        for category, items in validation_map[module.name].items():
            for title in items:
                completed = False
                db.add(
                    ValidationItem(
                        module_id=module.id,
                        category=category,
                        title=title,
                        required=True,
                        completed=completed,
                        responsible_user_id=module.cavaguti_owner_id,
                        completed_at=datetime.utcnow() if completed else None,
                    )
                )
                completed_counter += 1

        criteria = [
            ("Checklist obrigatório concluído", "100% dos itens obrigatórios concluídos", "100%"),
            ("Amostragem mínima validada", "No mínimo 30 registros da área validados", "30 registros"),
            ("Sem pendência crítica aberta", "Nenhuma pendência crítica bloqueando a virada", "Zero"),
            ("Aprovação do responsável Cavaguti", "Aceite formal do dono do processo", "Aprovado"),
            ("Aprovação final da diretoria quando aplicável", "Aceite executivo para encerramento do módulo", "Aprovado"),
        ]
        for title, desc, target in criteria:
            db.add(
                ApprovalCriterion(
                    module_id=module.id,
                    title=title,
                    description=desc,
                    target=target,
                    required=True,
                    completed=False,
                    approver_id=module.cavaguti_owner_id,
                )
            )

    # O projeto inicia sem registros demonstrativos de validação, importações,
    # tarefas, pendências ou decisões. Esses dados devem refletir somente a
    # operação real da implantação e serão preenchidos pelo usuário.

    dependencies = [
        (0, 7, "Dados de produtos e custos precisam estar confiáveis antes da formação de preço.", True),
        (0, 2, "Produtos e saldos importados alimentam a validação do estoque.", True),
        (0, 5, "Clientes, fornecedores, documentos e títulos sustentam o financeiro.", True),
        (1, 2, "Recebimento e abastecimento impactam a disponibilidade de estoque.", True),
        (2, 3, "Vendas dependem de saldo e disponibilidade corretos.", True),
        (7, 3, "Vendas dependem de tabelas e políticas comerciais aprovadas.", True),
        (3, 5, "Pedidos, faturamento e recebimentos geram reflexo financeiro.", True),
        (4, 2, "Devolução e garantia movimentam estoques bloqueados.", False),
        (4, 5, "Créditos, estornos e cartas de crédito geram reflexo financeiro.", True),
        (6, 5, "Benefícios, folha e pagamentos de RH impactam o financeiro.", False),
    ]
    for pred, succ, desc, critical in dependencies:
        db.add(
            Dependency(
                project_id=project.id,
                predecessor_module_id=modules[pred].id,
                successor_module_id=modules[succ].id,
                description=desc,
                is_critical=critical,
            )
        )

    db.commit()
