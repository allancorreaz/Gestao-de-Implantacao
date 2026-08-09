# Centro de Controle da Implantação Flex Smart

Portal interno para acompanhar a implantação do ERP Flex Smart na Cavaguti, consolidando metodologia, etapas, atividades, tickets, movimentações, anexos, tarefas, validações, pendências, decisões, usuários, auditoria e indicadores executivos.

**Versão:** 5.0.0  
**Tecnologia principal:** Python, FastAPI, SQLAlchemy, Jinja2, SQLite ou SQL Server  
**Uso previsto:** ambiente local de teste, serviço do Windows e implantação centralizada em VM/Proxmox ou contêiner.

---

## 1. Objetivo

O sistema foi construído para substituir controles dispersos em planilhas, e-mails, WhatsApp e memória operacional por uma base única, rastreável e consultável.

A solução permite:

- acompanhar as 32 etapas oficiais da metodologia Flex Smart;
- calcular automaticamente status e percentuais;
- registrar tickets do Movidesk e suas movimentações;
- importar novamente um ticket sem duplicá-lo;
- reconstruir ações compactadas do Excel em uma linha do tempo legível;
- considerar a primeira movimentação como data de abertura do ticket;
- anexar arquivos de qualquer formato aos tickets;
- criar tarefas, pendências, decisões e registros de CRM;
- controlar perfis de acesso;
- registrar logins, alterações e downloads;
- exportar relatórios completos em Excel;
- operar localmente ou em servidor central.

---

## 2. Principais módulos

| Módulo | Finalidade |
|---|---|
| Visão executiva | Percentual geral, semáforo da virada, bloqueios, tickets, etapas e gráficos |
| Etapas da implantação | Metodologia oficial, atividades, responsáveis, prazos e aprovações |
| Tickets Movidesk | Cadastro, importação incremental, linha do tempo, anexos e vínculo com o projeto |
| Módulos e checklists | Validações funcionais e critérios de aprovação |
| Dados para validar | Amostragem e conferência de cadastros importados |
| Pendências | Riscos, bloqueadores e ações necessárias |
| Tarefas | Atribuição, aceite, mudança de status e histórico |
| CRM e registros | Perguntas, respostas, observações e evidências |
| Importações ERP | Controle de cargas e resultados |
| Registro de decisões | Decisões formais, responsáveis, impacto e motivo |
| Dependências | Relações entre módulos e impedimentos |
| Responsabilidades | RACI e papéis dos envolvidos |
| Central de dados | Importação, exportação e modelos por cadastro |
| Usuários e acessos | Perfis, senhas, ativação e auditoria de login |
| Auditoria e rastreio | Alterações feitas no portal e diretamente no SQL Server |

---

## 3. Histórico Movidesk estruturado

A coluna `Ações` do relatório Movidesk pode vir como um texto único, sem quebras, por exemplo:

```text
2 - Ação criada por FLEX SMART em 29/06/2026 18:12Boa noiteSegue no anexo...
-----------------------------
3 - Ação criada por Allan Correa em 30/06/2026 16:14Boa tarde! Recebido...
```

A versão 5 identifica automaticamente:

- número da ação;
- autor;
- data e hora;
- organização, quando identificável;
- tipo da movimentação;
- conteúdo da resposta;
- ação mais antiga;
- ação mais recente.

O sistema transforma o conteúdo em cartões individuais da linha do tempo. A primeira ação encontrada passa a ser a data de abertura do ticket. A data da última ação continua sendo usada como última atualização.

### Reprocessamento automático

Tickets importados em versões anteriores são reprocessados automaticamente na primeira inicialização da versão 5.

O processo:

1. mantém o texto original em `actions_snapshot`;
2. remove somente movimentações antigas originadas da importação;
3. preserva movimentações manuais;
4. recria a linha do tempo estruturada;
5. grava a versão do parser no ticket;
6. não executa novamente quando o ticket já está atualizado.

---

## 4. Anexos dos tickets

O portal permite anexar múltiplos arquivos de qualquer extensão, incluindo:

- PDF;
- Excel e CSV;
- Word;
- imagens;
- áudio;
- vídeo;
- arquivos compactados;
- logs;
- scripts;
- documentos técnicos.

### Segurança dos anexos

Os arquivos:

- não ficam dentro da pasta pública do site;
- recebem um nome interno aleatório;
- preservam o nome original no banco;
- possuem hash SHA-256;
- exigem login para download;
- são baixados como anexo, não executados pelo navegador;
- registram usuário, data e IP no histórico de auditoria;
- podem ser vinculados ao ticket inteiro ou a uma movimentação específica.

O limite padrão é de **50 MB por arquivo** e pode ser alterado no `.env`:

```env
MAX_ATTACHMENT_MB=50
ATTACHMENTS_DIR=C:/FlexImplantacao/anexos
```

---

## 5. Perfis de acesso

| Perfil | Permissões principais |
|---|---|
| ADMIN principal | Controle irrestrito, cria outros administradores e protege a conta principal |
| ADMIN secundário | Administra cadastros, tickets, tarefas e usuários permitidos |
| PADRAO | Consulta, assume tarefas, muda status das próprias tarefas, registra CRM e anexa evidências |
| CONSULTA | Consulta, filtros e exportações; não altera dados |
| DIRETORIA | Visão executiva, relatórios, filtros e indicadores |

Cada pessoa deve usar uma conta individual. O compartilhamento de credenciais prejudica a rastreabilidade.

---

## 6. Arquitetura

```text
Navegador / Cliente Windows / RemoteApp
                 │
                 ▼
       FastAPI + Uvicorn
                 │
       SQLAlchemy ORM
                 │
       SQLite ou SQL Server
                 │
       Pasta privada de anexos
```

### Desenvolvimento local

- Banco padrão: `data/implantacao.db`;
- Backend: SQLite;
- Endereço: `http://127.0.0.1:8000`;
- Inicialização: `iniciar_windows.bat`.

### Ambiente compartilhado

- Banco recomendado: SQL Server;
- Aplicação executada como serviço do Windows ou contêiner;
- Acesso por IP ou DNS interno;
- RemoteApp liberado apenas para grupos autorizados do Active Directory;
- banco e anexos centralizados no servidor.

---

## 7. Instalação local

### Requisitos

- Windows 10 ou 11;
- Python 3.11 ou superior;
- acesso à internet na primeira instalação das dependências;
- 1 GB livre para o projeto e dependências, além do espaço dos anexos.

### Iniciar

1. Extraia o projeto em uma pasta sem sincronização do OneDrive.
2. Abra a pasta raiz.
3. Execute:

```text
iniciar_windows.bat
```

4. Acesse:

```text
http://127.0.0.1:8000
```

5. Use o administrador inicial configurado no `.env`.

O CMD precisa permanecer aberto somente quando o Uvicorn estiver sendo executado diretamente por esse arquivo `.bat`. Para eliminar a janela, instale o serviço do Windows após validar o portal.

---

## 8. Serviço do Windows

Execute como administrador:

```text
instalar_servico_windows.bat
```

Arquivos auxiliares:

```text
status_servico_windows.bat
reiniciar_servico_windows.bat
remover_servico_windows.bat
```

Os logs ficam em:

```text
logs/service-output.log
```

---

## 9. Banco de dados

### SQLite

Usado para teste em uma única máquina:

```text
data/implantacao.db
```

Não aparece no SSMS. Pode ser visualizado por ferramentas específicas para SQLite.

### SQL Server

Recomendado para múltiplos usuários e ambiente corporativo. Use:

```text
configurar_sqlserver_local.bat
```

O banco padrão é:

```text
FlexImplantacao
```

Após configurado, ele aparece no SSMS.

---

## 10. Importação de tickets

O número do ticket é a chave única.

Em uma nova importação:

- ticket inexistente: criado;
- ticket existente: atualizado;
- ação já registrada: ignorada;
- nova ação: adicionada;
- texto antigo compactado: reconstruído automaticamente.

A deduplicação usa hash formado por:

```text
número do ticket + número da ação + autor + data + conteúdo
```

---

## 11. Relatórios

A exportação completa inclui, entre outras, as abas:

- Resumo Executivo;
- Etapas;
- Atividades;
- Tickets;
- Movimentações;
- Anexos Tickets;
- Módulos;
- Pendências;
- Tarefas;
- Importações;
- Validações;
- Decisões;
- Usuários;
- CRM Interno;
- Histórico de Tarefas;
- Acessos;
- Auditoria da Aplicação;
- Auditoria SQL;
- Histórico de Importações.

---

## 12. Testes

Execute:

```bash
pytest -q
```

Cobertura mínima atual:

- separação das ações Movidesk;
- identificação de autor e data;
- ação pública migrada;
- reconstrução de histórico antigo;
- preservação de movimentação manual;
- definição da data de abertura;
- armazenamento de anexos e SHA-256.

---

## 13. Publicação no GitHub

Antes do primeiro envio:

```powershell
git init
git add .
git commit -m "Versão inicial do Centro de Controle da Implantação"
git branch -M main
git remote add origin URL_DO_REPOSITORIO
git push -u origin main
```

Nunca publique:

- `.env`;
- banco SQLite;
- backups `.bak`;
- anexos;
- logs;
- senhas;
- certificados;
- chaves de API.

O `.gitignore` já cobre esses itens.

---

## 14. Documentação complementar

- [Apresentação do projeto](docs/APRESENTACAO_PROJETO.md)
- [Arquitetura interna e funções](docs/ARQUITETURA_E_CODIGO.md)
- [Mapa de arquivos](docs/MAPA_DE_ARQUIVOS.md)
- [Modelo de dados](docs/MODELO_DE_DADOS.md)
- [Guia operacional e solução de erros](docs/GUIA_OPERACIONAL_E_ERROS.md)
- [Relatório técnico da versão 5](docs/RELATORIO_TECNICO_V5.md)
- [Atualização segura da versão 4 para a versão 5](docs/ATUALIZACAO_V4_PARA_V5.md)
- [Implantação em Proxmox](DEPLOY_PROXMOX.md)
- [Operação local e SQL Server](OPERACAO_LOCAL_E_SQLSERVER.md)
- [Importação Movidesk](IMPORTACAO_MOVIDESK.md)
- [Android](mobile/README_ANDROID.md)
- [InstallForge](installer/README_INSTALLFORGE.md)

---

## 15. Segurança

- altere a senha inicial imediatamente;
- use uma `SECRET_KEY` longa e aleatória;
- use HTTPS no ambiente definitivo;
- mantenha SQL Server e portal restritos à rede interna;
- libere RemoteApp somente para grupo AD autorizado;
- mantenha antivírus ativo na pasta de anexos;
- faça backup conjunto do banco e da pasta de anexos;
- teste restauração periodicamente;
- não permita que usuários compartilhem contas.

---

## Licença

Uso interno conforme o arquivo [LICENSE](LICENSE).

## Governança avançada (V7)
A versão 7 adiciona critérios obrigatórios, aprovação operacional e gerencial, progresso comprovado, índice de confiabilidade, plano de virada, painel de envelhecimento, escalonamentos sugeridos, reuniões com geração de registros, comparação Bimer × Flex Smart, gestão de riscos, histórico amigável e snapshots executivos semanais. Consulte `docs/GOVERNANCA_AVANCADA_V7.md`.
