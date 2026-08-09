# Atualização segura da versão 4 para a versão 5

## Objetivo

Atualizar somente os componentes relacionados a tickets, movimentações, anexos, exportações e documentação, preservando o banco de dados, usuários, tarefas, tickets e demais registros existentes.

## O que a atualização faz

1. valida se o portal está parado;
2. cria um backup datado em `backups/pre_v5_...`;
3. preserva `data/implantacao.db`, `.env` e anexos existentes;
4. substitui somente os arquivos da atualização;
5. remove caches antigos do Python;
6. mantém a versão anterior disponível no backup;
7. na próxima inicialização, cria as novas estruturas de banco e reconstrói uma única vez os históricos importados pelo parser antigo.

## Dados preservados

- usuários e perfis;
- projetos, etapas e atividades;
- tickets;
- tarefas e pendências;
- CRM e registros;
- auditoria;
- banco SQLite;
- configuração `.env`;
- anexos já existentes.

## Migração do histórico dos tickets

Na primeira abertura da versão 5, os tickets importados que ainda possuem o histórico compacto são processados automaticamente.

A rotina:

- utiliza a coluna de ações já armazenada no ticket;
- separa cada ação por número, autor e data;
- usa a primeira ação como abertura do ticket;
- recria somente as movimentações originadas da importação;
- preserva movimentações registradas manualmente no portal;
- marca o ticket com a versão 2 do parser para não reconstruí-lo novamente.

## Anexos

Os arquivos ficam fora do banco, por padrão em:

```text
data/attachments/<id-do-ticket>/
```

O banco armazena metadados, autoria, tamanho, hash e vínculo. O backup operacional precisa incluir o banco e essa pasta.

## Reversão

Em caso de falha:

1. pare o portal;
2. localize a pasta mais recente em `backups/pre_v5_...`;
3. restaure os arquivos de código da pasta `project_files`;
4. restaure `implantacao.db` e `.env` da pasta `data_and_config`;
5. reinicie a versão anterior.

Não apague o backup antes de concluir os testes da versão 5.
