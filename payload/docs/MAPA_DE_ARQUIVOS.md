# Mapa de Arquivos do Projeto

Este documento descreve todos os arquivos de código, configuração, interface, automação e implantação relevantes.

## Raiz do projeto

| Arquivo | Função |
|---|---|
| `README.md` | Apresentação pública, instalação, arquitetura e uso |
| `CHANGELOG.md` | Histórico das versões e alterações |
| `VERSION` | Número da versão atual |
| `LICENSE` | Condições de uso |
| `SECURITY.md` | Orientações de segurança e comunicação de falhas |
| `CONTRIBUTING.md` | Regras para contribuição no GitHub |
| `requirements.txt` | Dependências Python da aplicação |
| `requirements-windows-service.txt` | Dependências adicionais do serviço Windows |
| `.gitignore` | Impede publicação de segredos, bancos, anexos, logs e builds |
| `.env.example` | Configuração geral de exemplo |
| `.env.sqlserver.example` | Exemplo para SQL Server |
| `.env.docker.example` | Exemplo para Docker |
| `run.py` | Ponto de entrada do Uvicorn |
| `seed.py` | Inicialização manual da base e dados iniciais |
| `iniciar_windows.bat` | Cria ambiente virtual, instala dependências e inicia o portal |
| `configurar_sqlserver_local.bat` | Assistente para trocar o backend local para SQL Server |
| `instalar_servico_windows.bat` | Instala a aplicação como serviço |
| `reiniciar_servico_windows.bat` | Reinicia o serviço |
| `status_servico_windows.bat` | Consulta o estado do serviço |
| `remover_servico_windows.bat` | Remove o serviço |
| `Dockerfile` | Imagem da aplicação |
| `docker-compose.yml` | Aplicação, SQL Server e volumes em contêineres |
| `DEPLOY_PROXMOX.md` | Guia de implantação em VM/Proxmox |
| `OPERACAO_LOCAL_E_SQLSERVER.md` | Operação local e troca de banco |
| `IMPORTACAO_MOVIDESK.md` | Regras do importador de tickets |

## Pacote `app`

### Núcleo

| Arquivo | Função |
|---|---|
| `app/__init__.py` | Declara o pacote Python |
| `app/main.py` | Cria o FastAPI, filtros Jinja, startup, rotas principais, tickets e anexos |
| `app/database.py` | Engine, sessões, URL do banco, pool e SQLite |
| `app/models.py` | Todas as entidades SQLAlchemy |
| `app/migrations.py` | Migrações leves para bancos existentes |
| `app/seed_data.py` | Criação de projeto, módulos, usuário inicial e dados base |

### Segurança e auditoria

| Arquivo | Função |
|---|---|
| `app/auth.py` | Senhas, login, perfis, autorização, sessão e CSRF |
| `app/audit.py` | Registro explícito de eventos da aplicação |
| `app/audit_auto.py` | Contexto e captura automática de mudanças ORM |
| `app/admin_routes.py` | Usuários, perfis, administrador principal e auditoria |

### Regras de negócio

| Arquivo | Função |
|---|---|
| `app/services.py` | Importação da metodologia, regras de status, parser Movidesk, deduplicação e reprocessamento |
| `app/metrics.py` | Cálculo do dashboard e indicadores |
| `app/bulk_io.py` | Importação e exportação em massa por cadastro |
| `app/crm_routes.py` | Observações, perguntas, respostas e evidências |
| `app/data_routes.py` | Central de dados, modelos e uploads estruturados |
| `app/exports.py` | Relatórios XLSX/CSV, tickets, movimentações e anexos |
| `app/xlsx_utils.py` | Leitura simples e geração de XLSX pela biblioteca padrão |

## Templates HTML

| Arquivo | Tela |
|---|---|
| `app/templates/base.html` | Layout, menu, cabeçalho, sessão e componentes comuns |
| `app/templates/login.html` | Autenticação |
| `app/templates/dashboard.html` | Visão executiva |
| `app/templates/methodology.html` | Etapas oficiais |
| `app/templates/stage_detail.html` | Detalhes e atividades de uma etapa |
| `app/templates/modules.html` | Lista de módulos |
| `app/templates/module_detail.html` | Checklists e critérios de módulo |
| `app/templates/tickets.html` | Lista, cadastro e importação de tickets |
| `app/templates/ticket_detail.html` | Ticket, linha do tempo, anexos e CRM |
| `app/templates/tasks.html` | Lista de tarefas |
| `app/templates/task_detail.html` | Operação e histórico de tarefa |
| `app/templates/pendencies.html` | Pendências e bloqueadores |
| `app/templates/validations.html` | Validação de dados |
| `app/templates/imports.html` | Lotes de importação ERP |
| `app/templates/decisions.html` | Decisões formais |
| `app/templates/dependencies.html` | Dependências entre módulos |
| `app/templates/responsibilities.html` | Responsabilidades e RACI |
| `app/templates/crm.html` | CRM geral |
| `app/templates/data_center.html` | Central de importação/exportação |
| `app/templates/admin/users.html` | Usuários e acessos |
| `app/templates/admin/audit.html` | Logs e auditoria |
| `app/templates/admin/change_password.html` | Troca obrigatória de senha |

## Arquivos estáticos

| Arquivo | Função |
|---|---|
| `app/static/styles.css` | Identidade visual, responsividade, timeline e anexos |
| `app/static/manifest.webmanifest` | Instalação PWA |
| `app/static/service-worker.js` | Cache básico da PWA |
| `app/static/icons/icon-192.png` | Ícone PWA 192px |
| `app/static/icons/icon-512.png` | Ícone PWA 512px |
| `app/static/icons/portal.ico` | Ícone Windows |

## Scripts

| Arquivo | Função |
|---|---|
| `scripts/prepare_local_env.py` | Gera configuração local inicial |
| `scripts/setup_sqlserver_local.ps1` | Coleta parâmetros e prepara SQL Server |
| `scripts/bootstrap_sqlserver.py` | Inicializa tabelas e dados no SQL Server |
| `scripts/test_connection.py` | Testa a conexão configurada |
| `scripts/create_admin.py` | Cria administrador por linha de comando |
| `scripts/run_sql_assets.py` | Executa scripts SQL do projeto |
| `scripts/backup_sqlserver.ps1` | Faz backup `.bak` |
| `scripts/rebuild_database_audit.ps1` | Recria triggers de auditoria |
| `scripts/smoke_test.py` | Testes rápidos de páginas e funções principais |
| `scripts/init_git.ps1` | Inicializa o repositório Git |

## SQL

| Arquivo | Função |
|---|---|
| `sql/001_create_database.sql` | Cria banco, login e usuário técnico |
| `sql/002_create_database_audit.sql` | Cria tabela e triggers de auditoria |
| `sql/003_management_views.sql` | Views para gestão e SSMS |
| `sql/004_rebuild_audit_after_schema_change.sql` | Reconstrói auditoria após mudança estrutural |

## Serviço do Windows

| Arquivo | Função |
|---|---|
| `service/windows_service.py` | Executa Uvicorn como serviço e grava logs |

## Cliente Windows

| Arquivo | Função |
|---|---|
| `client/launcher.py` | Cliente leve que verifica e abre o endereço do portal |
| `client/client_config.example.json` | URL e parâmetros do cliente |
| `client/build_launcher.ps1` | Compila o cliente com PyInstaller |
| `client/requirements-build.txt` | Dependências de compilação |

## InstallForge

| Arquivo | Função |
|---|---|
| `installer/README_INSTALLFORGE.md` | Procedimento para criar instalador Windows |
| `installer/prepare_payload.ps1` | Monta arquivos que entrarão no setup |
| `installer/build_installforge.ps1` | Aciona o build do projeto InstallForge |

## Android/PWA

| Arquivo | Função |
|---|---|
| `mobile/README_ANDROID.md` | Guia Android |
| `mobile/package.json` | Dependências Capacitor |
| `mobile/capacitor.config.template.json` | Modelo de configuração |
| `mobile/build_android_apk.ps1` | Prepara build APK |
| `mobile/www/index.html` | Página inicial do contêiner mobile |

## GitHub Actions

| Arquivo | Função |
|---|---|
| `.github/workflows/ci.yml` | Instala dependências e executa testes |
| `.github/workflows/build-windows-client.yml` | Compila o cliente Windows no GitHub |

## Testes

| Arquivo | Cobertura |
|---|---|
| `tests/test_movidesk_parser.py` | Parser, autores, datas e migração de ação pública |
| `tests/test_ticket_history_upgrade.py` | Reprocessamento e preservação de histórico manual |
| `tests/test_attachment_storage.py` | Armazenamento, nome interno e hash |

## Dados versionados

| Arquivo | Função |
|---|---|
| `data/MODELO_IMPLANTACAO.xlsx` | Metodologia oficial importada no primeiro uso |

Os arquivos abaixo não devem ser versionados:

```text
data/implantacao.db
data/attachments/
.env
logs/
backups/
*.bak
```
