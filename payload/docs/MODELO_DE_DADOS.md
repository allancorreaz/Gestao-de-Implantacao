# Modelo de Dados

## Visão geral

O banco organiza dados de implantação, usuários, tickets, tarefas, CRM, validações e auditoria.

## Relações principais

```text
Project
 ├── Module
 │    ├── ValidationItem
 │    └── ApprovalCriterion
 ├── ImplementationStage
 │    └── ImplementationActivity
 │         └── Ticket
 ├── Task
 ├── PendingItem
 ├── ImportBatch
 ├── DataValidationRecord
 ├── DecisionRecord
 └── CRMInteraction

Ticket
 ├── TicketMovement
 │    └── TicketAttachment (opcional)
 └── TicketAttachment

User
 ├── AccessLog
 ├── AuditLog
 ├── TaskStatusHistory
 ├── CRMInteraction
 └── TicketAttachment
```

## Tabelas de tickets

### `tickets`

Chave de negócio: `project_id + ticket_number`.

| Campo | Finalidade |
|---|---|
| id | Identificador interno |
| project_id | Projeto |
| ticket_number | Número Movidesk |
| title | Assunto |
| description | Descrição original |
| status | Situação atual |
| urgency | Prioridade |
| category | Categoria |
| movidesk_owner | Responsável atual |
| waiting_on | Quem precisa agir |
| opened_at | Primeira ação |
| updated_at | Última ação |
| actions_snapshot | Texto bruto das ações |
| actions_snapshot_hash | Hash do texto bruto |
| actions_parser_version | Versão já aplicada |

### `ticket_movements`

| Campo | Finalidade |
|---|---|
| ticket_id | Ticket pai |
| external_action_number | Número da ação Movidesk |
| movement_date | Data da fala |
| author | Quem falou |
| organization | Organização identificada |
| movement_type | Abertura, resposta, solicitação, reunião ou encerramento |
| description | Texto formatado |
| source_hash | Chave de deduplicação |
| source_origin | Manual, importado ou reprocessado |

### `ticket_attachments`

| Campo | Finalidade |
|---|---|
| ticket_id | Ticket pai |
| movement_id | Movimentação opcional |
| original_name | Nome que o usuário enviou |
| stored_name | Nome físico aleatório |
| relative_path | Caminho interno |
| content_type | MIME informado |
| size_bytes | Tamanho |
| sha256 | Integridade |
| description | Contexto do arquivo |
| uploaded_by_id | Usuário |
| created_at | Data de envio |

## Integridade

- chave única de ticket por projeto;
- chaves estrangeiras ativadas;
- exclusão de ticket remove movimentações e anexos relacionados pelo ORM;
- arquivo físico deve ser incluído no plano de backup;
- hash permite conferir integridade e duplicidade futura.

## Backup correto

Um backup completo precisa conter:

1. banco de dados;
2. pasta `data/attachments` ou caminho definido em `ATTACHMENTS_DIR`;
3. arquivo `.env` guardado em local seguro;
4. código da mesma versão do portal.

Sem a pasta de anexos, os metadados continuarão no banco, mas o download retornará arquivo não localizado.
