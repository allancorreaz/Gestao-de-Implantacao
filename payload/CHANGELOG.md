## 7.1.0
- Corrige erro 500 no detalhamento de tickets (`html` não importado).
- Centraliza todas as importações e exportações em Dados / Importação e Dados / Exportação.
- Restringe a Central de Dados a administradores.
- Remove controles em lote das páginas operacionais.
- Organiza o menu em módulos e submódulos.
- Inclui gestão de treinamentos, validações, links, gravações e vídeo de boas-vindas.
- Inclui modelos XLSX/CSV para treinamentos e recursos do projeto.

# Changelog

## 5.0.0 — Histórico Movidesk estruturado e anexos auditáveis

- Separação automática das ações concatenadas na célula `Ações` do Movidesk.
- Identificação individual do número da ação, autor, data, organização e conteúdo.
- Reconstrução automática dos históricos já importados, preservando movimentações manuais.
- Uso da data da primeira movimentação como data de abertura do ticket.
- Formatação dos textos em parágrafos, saudações, assinaturas, links e títulos legíveis.
- Tratamento de ações públicas antigas incorporadas em tickets migrados.
- Upload de múltiplos anexos em qualquer formato, com limite configurável.
- Armazenamento privado, download autenticado, SHA-256 e auditoria de upload/download.
- Vínculo opcional do anexo a uma movimentação específica.
- Nova aba `Anexos Tickets` na exportação completa.
- Testes automatizados do parser, reprocessamento e armazenamento de anexos.
- Documentação pública, técnica, operacional, de dados e mapa de arquivos.

## 4.0.0 — Importação incremental e operação como serviço

- Importação Movidesk em uma única planilha XLSX ou CSV com as colunas oficiais informadas.
- UPSERT por número do ticket: registros existentes são atualizados sem duplicação.
- Detecção por hash das ações já importadas; somente novas movimentações entram na linha do tempo.
- Histórico rastreável das importações, linhas ignoradas e erros.
- Exportação de tickets no mesmo modelo em XLSX e CSV.
- Administrador principal protegido, com autorização exclusiva para criar e gerenciar outros administradores.
- Exportação de acessos, saídas e tentativas de login.
- Justificativa e origem das movimentações visíveis no portal e nos relatórios.
- Serviço do Windows com inicialização automática e reinício em caso de falha, eliminando a necessidade de manter CMD aberto.
- Atalho opcional para migrar o banco local SQLite para SQL Server e administrá-lo pelo SSMS.

## 3.0.0

- Perfis de acesso, CRM, auditoria, importação/exportação em massa, SQL Server e preparação para publicação.

## 6.0.0
- Central única de importação e exportação.
- Textos e respostas de tickets com apresentação estruturada.
- Identificação de respostas recebidas por e-mail.
- Atalho contextual para consulta no Movidesk.
- Comunicação explícita da base de conhecimento e da regra de progresso auditável.

## 7.0.0 — Governança avançada
- Critérios obrigatórios de conclusão por atividade.
- Aprovação operacional e gerencial em dois níveis.
- Progresso comprovado e índice de confiabilidade.
- Plano de virada com contingência e bloqueios Go/No-Go.
- Painel de envelhecimento e escalonamento recomendado.
- Reuniões com geração de tarefas, pendências e decisões.
- Comparação Bimer × Flex Smart com conformidade calculada.
- Gestão de riscos por probabilidade × impacto.
- Histórico amigável e snapshots executivos semanais.

## 7.2.0
- Atualizador consolidado V7 → V7.2 com correção da página de tickets da V7.1.
- Arquivamento automático do pacote em `updates/V7.2.0`.
- Backup automático e confirmado da versão anterior em `backup/atualizacoes/V<versão>`.
- Backup diário consistente às 20h com retenção configurável.
- Backup compatível com SQLite e preparado para SQL Server.
- Documentação de migração, restauração e operação sem CMD.
