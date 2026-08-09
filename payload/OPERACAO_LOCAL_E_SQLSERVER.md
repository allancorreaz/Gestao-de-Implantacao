# Operação local, serviço do Windows e SQL Server

## Por que o CMD precisava permanecer aberto

O banco de dados apenas armazena informações. Quem recebe as requisições do navegador e executa o FastAPI é o processo Uvicorn. No modo `iniciar_windows.bat`, esse processo roda em primeiro plano dentro do CMD; ao fechar a janela, o processo é encerrado.

## Alternativa sem CMD

Execute `instalar_servico_windows.bat` como administrador. O portal será registrado como o serviço `FlexImplantacaoPortal`, iniciará automaticamente com o Windows e gravará os logs em `logs/service-output.log`.

Arquivos administrativos:

- `status_servico_windows.bat`
- `reiniciar_servico_windows.bat`
- `remover_servico_windows.bat`

## Banco do teste local

Sem `DATABASE_URL` no arquivo `.env`, a aplicação usa:

`data/implantacao.db`

Esse arquivo é SQLite. Ele não aparece no SSMS. Pode ser consultado com DB Browser for SQLite ou uma extensão SQLite no VS Code.

## Banco visível no SSMS

Para usar SQL Server, execute `configurar_sqlserver_local.bat`. O assistente cria o banco `FlexImplantacao`, configura o usuário técnico e grava a conexão no `.env`. Depois disso, o banco aparece em:

`SSMS > Databases > FlexImplantacao`

A alteração deve ser feita somente depois de validar o portal e realizar backup do SQLite, porque SQLite e SQL Server são bancos distintos.

## Futuro servidor/VM

Na VM Windows, use o mesmo serviço com `APP_HOST=0.0.0.0`. Em Portainer/Docker, use o `docker-compose.yml` com política de reinício. Nos dois casos existe um processo da aplicação permanentemente ativo; ele apenas deixa de depender de uma janela CMD.
