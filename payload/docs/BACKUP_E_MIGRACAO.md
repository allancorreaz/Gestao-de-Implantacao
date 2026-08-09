# Backup, atualização e migração

## Organização automática

A partir da versão 7.2, o atualizador organiza os arquivos dentro da própria instalação:

```text
portal/
├── backup/
│   ├── atualizacoes/V7.0.0/backup_AAAA-MM-DD_HH-MM-SS/
│   └── diario/V7.2.0/AAAA-MM-DD_HH-MM-SS/
├── updates/
│   └── V7.2.0/AAAA-MM-DD_HH-MM-SS/
└── logs/
```

O usuário não precisa criar pastas manualmente. Antes de atualizar, o instalador mostra a versão atual, a versão de destino e pede confirmação.

## Backup diário às 20h

Execute `instalar_backup_diario.bat`. O arquivo cria a tarefa agendada `FlexImplantacao_Backup_Diario_20h` e oferece um teste imediato.

O backup SQLite usa a API nativa de backup do SQLite, evitando uma cópia inconsistente do arquivo aberto. Em SQL Server, o mesmo fluxo usa `BACKUP DATABASE` com `CHECKSUM` e `RESTORE VERIFYONLY`, desde que as variáveis abaixo estejam configuradas.

```env
BACKUP_ROOT=./backup
BACKUP_RETENTION_DAYS=30
BACKUP_SQLSERVER_NAME=localhost
BACKUP_SQLSERVER_DATABASE=FlexImplantacao
BACKUP_SQLSERVER_USE_WINDOWS_AUTH=true
BACKUP_SQLSERVER_USER=
BACKUP_SQLSERVER_PASSWORD=
```

## Preparação para migração

1. Execute um backup manual com `executar_backup_agora.bat`.
2. Confirme `backup_manifest.json` e o banco dentro da pasta gerada.
3. Instale a aplicação na VM ou no contêiner.
4. Configure o `.env` do ambiente de destino.
5. Para SQL Server, execute os scripts em `sql/` e valide pelo SSMS.
6. Restaure dados e anexos.
7. Teste login, permissões, importações, relatórios, tarefas e auditoria.
8. Instale o portal como serviço do Windows ou contêiner; não dependa de CMD aberto.
9. Instale o backup diário no ambiente definitivo.

## Progresso e diretoria

O percentual executivo não deve ser digitado manualmente. Ele deriva de atividades aplicáveis, critérios obrigatórios, evidências, validação operacional, aprovação gerencial e bloqueios. Itens `Não aplicável` são excluídos da média. O painel deve sempre exibir também confiabilidade, bloqueios, riscos, envelhecimento e data da última atualização.
