# Arquitetura Interna e Código

## 1. Visão arquitetural

O projeto utiliza arquitetura web em camadas:

```text
Camada de apresentação
Jinja2 + HTML + CSS
        │
Camada HTTP
FastAPI + Starlette
        │
Camada de regras
services.py + metrics.py + rotas especializadas
        │
Camada de persistência
SQLAlchemy ORM
        │
SQLite / SQL Server / PostgreSQL preparado
        │
Armazenamento privado de anexos
Sistema de arquivos do servidor
```

## 2. Bibliotecas principais

| Biblioteca | Uso |
|---|---|
| FastAPI | Rotas HTTP, formulários, upload e respostas |
| Starlette | Sessão, arquivos estáticos, respostas e base ASGI |
| Uvicorn | Servidor ASGI |
| SQLAlchemy | Modelos, consultas, transações e compatibilidade entre bancos |
| Jinja2 | Renderização das telas HTML |
| python-multipart | Recebimento de formulários e arquivos |
| itsdangerous | Dependência de segurança usada pelas sessões |
| python-dotenv | Leitura do arquivo `.env` |
| pyodbc | Conexão com SQL Server |
| psycopg | Conexão opcional com PostgreSQL |
| openpyxl | Exportações compatíveis com Excel no módulo existente |
| httpx | Testes e integrações HTTP futuras |
| pytest | Testes automatizados |
| pywin32 | Serviço do Windows |
| PyInstaller | Compilação do cliente Windows |

## 3. Fluxo de inicialização

Arquivo principal: `app/main.py`.

Na inicialização:

1. o SQLAlchemy cria tabelas ausentes;
2. `apply_lightweight_migrations()` adiciona colunas em bancos existentes;
3. `seed_database()` cria dados iniciais;
4. o modelo oficial de implantação é importado se ainda não houver etapas;
5. `upgrade_imported_ticket_histories()` reconstrói tickets importados por versões antigas;
6. o Uvicorn começa a atender requisições.

## 4. Modelos de dados principais

### `Ticket`

Representa o atendimento principal.

Campos relevantes:

- `ticket_number`: chave estável do Movidesk;
- `title`: assunto;
- `description`: descrição original;
- `status`;
- `urgency`;
- `waiting_on`;
- `opened_at`: data da primeira movimentação;
- `updated_at`: data da ação mais recente;
- `actions_snapshot`: texto bruto importado;
- `actions_snapshot_hash`: hash do texto bruto;
- `actions_parser_version`: versão do mecanismo de leitura;
- vínculos com módulo, etapa e atividade.

### `TicketMovement`

Representa uma fala ou atualização individual.

Campos relevantes:

- `external_action_number`;
- `movement_date`;
- `author`;
- `organization`;
- `movement_type`;
- `description`;
- `status_after`;
- `waiting_on_after`;
- `source_hash`;
- `source_origin`.

### `TicketAttachment`

Representa um arquivo anexado.

Campos:

- nome original;
- nome interno;
- caminho relativo;
- tipo MIME;
- tamanho;
- SHA-256;
- descrição;
- usuário que enviou;
- data;
- ticket;
- movimentação opcional.

## 5. Parser das ações Movidesk

Arquivo: `app/services.py`.

### `parse_movidesk_actions(value)`

Responsável por separar todas as ações da célula do Excel.

Etapas:

1. remove HTML sem apagar o texto;
2. localiza marcadores no padrão `N - Ação criada por AUTOR em DATA`;
3. identifica o início e fim de cada ação;
4. extrai número, autor e data;
5. formata o corpo em parágrafos;
6. identifica organização quando possível;
7. trata ações públicas embutidas em tickets migrados;
8. devolve objetos `ParsedMovideskAction`.

### `_format_movement_body(value)`

Reinsere quebras em:

- saudações;
- frases coladas;
- assinaturas;
- cargos;
- empresas;
- telefones;
- links;
- títulos de devolutivas extensas.

O método não remove conteúdo. Ele apenas melhora a apresentação.

### `_movement_hash(...)`

Gera a assinatura utilizada para impedir duplicidade:

```text
ticket + ação + autor + data + conteúdo
```

### `rebuild_imported_ticket_history(db, ticket)`

Reconstrói um ticket antigo:

- remove somente movimentações importadas;
- preserva movimentações manuais;
- recria os cartões;
- atualiza abertura;
- marca a versão do parser.

### `upgrade_imported_ticket_histories(db)`

Executa o processo acima para todos os tickets antigos que ainda não passaram pela versão 2 do parser.

## 6. Upload e download de anexos

Arquivo: `app/main.py`.

### `_safe_original_filename(value)`

Remove caracteres inválidos do nome exibido, sem alterar o conteúdo do arquivo.

### `_store_ticket_upload(ticket_id, upload)`

- cria pasta privada por ticket;
- gera nome interno com UUID;
- lê o arquivo em blocos de 1 MB;
- calcula SHA-256 durante a gravação;
- valida limite de tamanho;
- remove arquivo parcial em caso de erro;
- devolve metadados para gravação no banco.

### `ticket_attachment_add(...)`

- exige login;
- permite ADMIN e PADRAO;
- valida CSRF;
- aceita múltiplos arquivos;
- permite vínculo com movimentação;
- grava metadados;
- registra auditoria.

### `ticket_attachment_download(...)`

- exige login;
- valida vínculo entre ticket e arquivo;
- impede path traversal;
- verifica existência física;
- registra auditoria;
- força download como anexo.

## 7. Segurança

### Sessão

`SessionMiddleware` mantém a sessão do usuário. A chave deve ser trocada no `.env`.

### CSRF

Formulários de alteração utilizam token gerado por `ensure_csrf()` e validado por `validate_csrf()`.

### Senhas

Senhas são armazenadas com PBKDF2-HMAC-SHA256 e salt aleatório.

### Permissões

As funções de `app/auth.py` centralizam a autorização:

- `ensure_admin`;
- `ensure_super_admin`;
- `ensure_editor`;
- `ensure_task_operator`;
- `ensure_interaction_user`.

### Auditoria

Existem duas camadas:

- `AuditLog`: ações feitas pelo portal;
- `DatabaseChangeAudit`: alterações capturadas por triggers no SQL Server.

## 8. Relatórios

Arquivo: `app/exports.py`.

### `full_report_xlsx(db, project)`

Monta o relatório geral com todas as áreas do projeto.

A versão 5 adiciona:

- número externo da ação;
- autor e organização corretos;
- origem da movimentação;
- aba `Anexos Tickets`;
- hash e metadados dos arquivos.

### `tickets_export_xlsx` e `tickets_export_csv`

Exportam os tickets e suas ações em ordem cronológica.

## 9. Regras de status

Arquivo: `app/services.py` e `app/metrics.py`.

As funções calculam:

- status de atividade;
- progresso da atividade;
- status da etapa;
- progresso da etapa;
- status do módulo;
- progresso geral;
- bloqueios de virada.

A regra considera tarefas, tickets, pendências, critérios e aprovações.

## 10. Banco e migrações

### `app/database.py`

- resolve a URL do banco;
- cria engine;
- configura pool;
- habilita chave estrangeira no SQLite;
- fornece sessões.

### `app/migrations.py`

Migrações leves e idempotentes para SQLite e SQL Server.

A versão 5 adiciona:

- `tickets.actions_parser_version`;
- `ticket_movements.external_action_number`.

A tabela `ticket_attachments` é criada por `Base.metadata.create_all()`.

## 11. Testes

### `test_movidesk_parser.py`

Valida separação, autores, datas e ação migrada.

### `test_ticket_history_upgrade.py`

Valida reconstrução, preservação de registros manuais e data de abertura.

### `test_attachment_storage.py`

Valida nome interno, persistência e SHA-256.

## 12. Decisões técnicas importantes

### Banco não mantém o site no ar

O banco armazena dados. O Uvicorn recebe as requisições. Por isso é necessário:

- CMD aberto no teste;
- serviço do Windows;
- ou contêiner em produção.

### Anexo fora do banco

O binário não é armazenado dentro do SQL Server. O banco mantém metadados e o arquivo fica na pasta privada. Isso reduz o crescimento do banco e simplifica backup de arquivos grandes.

### Reprocessamento idempotente

O campo `actions_parser_version` impede que o histórico seja reconstruído toda vez que o sistema reinicia.

### Preservação do texto bruto

`actions_snapshot` mantém o conteúdo original para auditoria e futuras melhorias do parser.
