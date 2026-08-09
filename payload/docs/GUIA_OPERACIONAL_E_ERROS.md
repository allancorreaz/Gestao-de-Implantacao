# Guia Operacional e Solução de Erros

## 1. Portal não abre

### Sintoma

```text
Não é possível acessar 127.0.0.1:8000
```

### Verificação

1. confira se o CMD ou serviço está ativo;
2. procure `Uvicorn running on`;
3. execute:

```powershell
Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
```

### Solução

- se não houver processo, execute `iniciar_windows.bat`;
- se for serviço, execute `status_servico_windows.bat`;
- consulte `logs/service-output.log`.

## 2. Porta 8000 em uso

### Sintoma

```text
[Errno 10048] only one usage of each socket address
```

### Solução

```powershell
Get-NetTCPConnection -LocalPort 8000
Get-Process -Id ID_DO_PROCESSO
```

Encerre apenas o processo identificado ou altere `APP_PORT` no `.env`.

## 3. Erro de banco SQLite bloqueado

### Sintoma

```text
database is locked
```

### Causa

- mais de uma instância escrevendo no SQLite;
- ferramenta externa mantendo transação aberta;
- uso compartilhado inadequado.

### Solução

- feche a segunda instância;
- não abra o `.db` para edição durante o uso;
- migre para SQL Server antes de liberar múltiplos usuários.

## 4. Banco não aparece no SSMS

Se o rodapé mostra `Banco: SQLite`, o arquivo não aparecerá no SSMS.

O SSMS administra SQL Server. Para aparecer nele, configure o backend SQL Server.

## 5. Erro de conexão SQL Server

### Possíveis mensagens

```text
Login failed for user
Data source name not found
SSL Provider certificate chain was issued by an authority that is not trusted
```

### Verificações

- nome da instância;
- serviço SQL Server ativo;
- ODBC Driver 18 instalado;
- login e senha;
- banco `FlexImplantacao` existente;
- TCP/IP habilitado;
- firewall;
- `TrustServerCertificate=yes` em homologação.

Execute:

```text
scripts/test_connection.py
```

## 6. Ticket continua com um único bloco grande

### Causa provável

- aplicação ainda executa versão anterior;
- serviço não foi reiniciado;
- banco ainda não recebeu a migração;
- `actions_snapshot` está vazio.

### Solução

1. confirme `VERSION = 5.0.0`;
2. pare o processo antigo;
3. limpe `__pycache__`;
4. reinicie;
5. verifique `tickets.actions_parser_version`;
6. confirme a existência de várias linhas em `ticket_movements`.

Consulta SQL Server:

```sql
SELECT id, ticket_number, opened_at, actions_parser_version
FROM tickets
ORDER BY id DESC;

SELECT ticket_id, external_action_number, movement_date, author, source_origin
FROM ticket_movements
ORDER BY ticket_id, movement_date;
```

## 7. Autor incorreto

O autor deve vir do marcador `Ação criada por`.

A organização pode ficar como não identificada quando não existir assinatura ou indicação clara. Isso evita inventar vínculo incorreto.

## 8. Data de abertura incorreta

A versão 5 usa a menor data das ações.

Verifique:

```sql
SELECT t.ticket_number,
       t.opened_at,
       MIN(m.movement_date) AS primeira_acao
FROM tickets t
LEFT JOIN ticket_movements m ON m.ticket_id = t.id
GROUP BY t.ticket_number, t.opened_at;
```

Movimentações manuais antigas podem ter data anterior à importação. A regra de abertura considera o histórico importado reconstruído.

## 9. Anexo não envia

### Possíveis causas

- arquivo maior que o limite;
- pasta sem permissão de escrita;
- antivírus bloqueou;
- volume cheio;
- nome inválido;
- sessão sem permissão.

### Verificações

- `MAX_ATTACHMENT_MB`;
- `ATTACHMENTS_DIR`;
- espaço livre;
- usuário do serviço;
- permissões NTFS.

O usuário do serviço precisa de leitura e gravação na pasta.

## 10. Download retorna arquivo não localizado

### Causa

O banco tem metadados, mas o arquivo físico não foi copiado ou foi removido.

### Solução

- restaure a pasta de anexos do mesmo backup do banco;
- confirme `relative_path`;
- não mova a pasta sem atualizar `ATTACHMENTS_DIR`.

## 11. Backup incompleto

Backup apenas do banco não inclui os binários.

Faça backup de:

```text
Banco FlexImplantacao
data/attachments ou ATTACHMENTS_DIR
.env
```

## 12. Erro 403

Significa que o usuário está autenticado, mas não possui permissão.

- CONSULTA e DIRETORIA não alteram dados;
- PADRAO registra CRM, evidências e opera tarefas permitidas;
- ADMIN mantém cadastros;
- somente ADMIN principal administra outros administradores conforme as regras.

## 13. Erro CSRF

### Sintoma

```text
Token CSRF inválido
```

### Solução

- atualize a página;
- faça login novamente;
- não envie formulário aberto antes de reiniciar o serviço;
- confira a estabilidade da `SECRET_KEY`.

## 14. Serviço do Windows inicia e para

Consulte:

```text
logs/service-output.log
```

Causas comuns:

- caminho incorreto;
- ambiente virtual removido;
- `.env` inválido;
- porta ocupada;
- banco indisponível;
- usuário do serviço sem permissão.

## 15. Atualização de versão

Procedimento seguro:

1. backup do banco;
2. backup dos anexos;
3. backup do `.env`;
4. parar serviço/CMD;
5. substituir código;
6. preservar `data` e `.env`;
7. iniciar manualmente;
8. verificar migrações;
9. executar testes;
10. reinstalar/reiniciar serviço.

## 16. Relatórios para diagnóstico

### Tickets sem ação

```sql
SELECT t.ticket_number, t.title
FROM tickets t
LEFT JOIN ticket_movements m ON m.ticket_id = t.id
GROUP BY t.ticket_number, t.title
HAVING COUNT(m.id) = 0;
```

### Tickets com apenas uma ação e snapshot extenso

```sql
SELECT t.ticket_number,
       LEN(t.actions_snapshot) AS tamanho_snapshot,
       COUNT(m.id) AS movimentos
FROM tickets t
LEFT JOIN ticket_movements m ON m.ticket_id = t.id
GROUP BY t.ticket_number, t.actions_snapshot
HAVING COUNT(m.id) <= 1 AND LEN(t.actions_snapshot) > 500;
```

### Anexos sem arquivo físico

O banco fornece os caminhos. A verificação física deve ser feita por script no servidor.

### Importações com erro

```sql
SELECT TOP 100 *
FROM import_jobs
WHERE error_count > 0
ORDER BY started_at DESC;
```

## 17. Avisos de depreciação nos testes

O aviso sobre `on_event` do FastAPI e `datetime.utcnow()` não impede execução. Está documentado para modernização futura.
