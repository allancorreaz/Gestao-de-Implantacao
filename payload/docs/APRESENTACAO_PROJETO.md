# Apresentação do Projeto

## Centro de Controle da Implantação Flex Smart — Cavaguti

### Visão geral

O Centro de Controle da Implantação é um portal interno criado para concentrar tudo o que precisa ser acompanhado durante a troca do ERP Alterdata Bimer pelo Flex Smart.

O projeto transforma a implantação em um processo mensurável, rastreável e visual. Em vez de depender de planilhas isoladas, mensagens, e-mails e lembranças individuais, o portal mantém uma fonte única de informação.

### Problema que o projeto resolve

Durante uma implantação de ERP, existem atividades de naturezas diferentes:

- importação e validação de cadastros;
- treinamento de usuários;
- parametrização;
- levantamento de requisitos;
- chamados técnicos;
- decisões da diretoria;
- tarefas da Cavaguti e da Flex Smart;
- impedimentos para a virada;
- documentos, prints, planilhas, áudios e evidências;
- aceite dos setores;
- acompanhamento de prazo.

Quando essas informações ficam espalhadas, surgem riscos de:

- perda de prazos;
- duplicidade de demandas;
- decisões sem registro;
- dificuldade para saber quem está responsável;
- falta de comprovação sobre o que foi solicitado;
- problemas repetidos;
- divergência entre diretoria, TI, usuários e fornecedor;
- virada sem critérios objetivos.

### Solução proposta

O portal organiza a implantação em cinco camadas:

1. **Metodologia oficial:** etapas e atividades do modelo Flex Smart.
2. **Execução:** tarefas, checklists, validações e importações.
3. **Atendimento:** tickets, movimentações, anexos e CRM interno.
4. **Governança:** responsáveis, decisões, dependências e auditoria.
5. **Gestão:** indicadores, percentuais, gráficos e semáforo da virada.

### Benefícios esperados

- visão executiva para a diretoria;
- redução de controles manuais;
- histórico completo dos tickets;
- identificação de quem falou e quando;
- registro de evidências em arquivos;
- clareza sobre bloqueadores;
- cálculo automático de progresso;
- acesso controlado por perfil;
- rastreamento de alterações;
- exportação de relatórios em Excel;
- possibilidade de uso por RemoteApp;
- banco central no SQL Server;
- estrutura pronta para GitHub e evolução técnica.

## Público do sistema

### Administrador principal

Responsável pela governança completa do portal. Pode criar outros administradores, usuários, tarefas, tickets, cadastros e regras.

### Administradores secundários

Apoiam a manutenção operacional sem poder remover ou rebaixar o administrador principal.

### Usuários padrão

Acompanham o projeto, assumem tarefas, registram observações, perguntas, respostas e evidências.

### Diretoria

Visualiza indicadores, relatórios, riscos, pendências e situação da virada, sem alterar cadastros.

### Consulta

Acessa pesquisas, filtros e exportações, sem editar dados.

## Destaque da versão 5

A versão 5 corrige a apresentação do histórico dos tickets Movidesk. O relatório exportado pode colocar todas as ações dentro de uma única célula, sem separação visual.

O novo mecanismo reconhece cada ação e extrai:

- número da ação;
- autor;
- data e hora;
- organização;
- conteúdo;
- tipo da movimentação;
- ordem cronológica.

Também passa a utilizar a data da primeira movimentação como data de abertura do ticket.

## Gestão de anexos

Qualquer arquivo necessário para comprovação pode ser vinculado ao ticket:

- documento validado;
- planilha;
- print;
- vídeo;
- áudio;
- log;
- PDF;
- script;
- arquivo compactado.

O arquivo não fica exposto diretamente pela internet. O download exige login e é auditado.

## Indicadores principais

- percentual geral da implantação;
- etapa atual;
- etapas concluídas;
- etapas bloqueadas;
- etapas aguardando aprovação;
- atividades aprovadas;
- tickets abertos;
- tickets resolvidos;
- tickets sem atualização;
- tickets que bloqueiam a virada;
- registros importados;
- taxa de sucesso das importações;
- validação dos dados;
- responsáveis aguardados;
- envelhecimento dos tickets;
- tarefas por responsável;
- pendências críticas.

## Implantação técnica recomendada

### Fase 1 — teste local

- SQLite;
- acesso em `127.0.0.1`;
- validação funcional;
- importação de amostra;
- criação de usuários de teste.

### Fase 2 — servidor de homologação

- VM dedicada no Proxmox;
- SQL Server separado do Bimer;
- serviço do Windows ou contêiner;
- acesso por IP interno;
- backup automático.

### Fase 3 — liberação controlada

- cliente Windows via RemoteApp;
- grupo de segurança no Active Directory;
- GPO somente para usuários autorizados;
- perfis internos no portal;
- HTTPS e nome DNS interno.

## Critério de sucesso

O projeto será considerado efetivo quando qualquer responsável puder responder rapidamente:

- qual é a etapa atual;
- o que está atrasado;
- quem precisa agir;
- quais tickets estão parados;
- o que bloqueia a virada;
- quais decisões foram tomadas;
- quais evidências existem;
- qual foi a última atualização;
- qual percentual está concluído;
- quais dados ainda não foram validados.
