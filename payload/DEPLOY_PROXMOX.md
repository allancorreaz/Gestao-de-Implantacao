# Implantação no servidor Proxmox

## Arquitetura recomendada

Crie uma **VM Linux x86-64** no Proxmox e execute nela o Docker Compose deste repositório. A VM terá dois serviços:

- `portal`: aplicação web FastAPI;
- `sqlserver`: SQL Server com volume persistente.

As estações não recebem cópias do banco. Elas acessam um único endereço pelo navegador, PWA ou cliente Windows. Assim, usuários, permissões, tarefas, tickets e auditoria permanecem centralizados.

## Requisitos da VM

- Ubuntu Server 24.04 LTS ou Debian 12;
- 4 vCPU;
- 8 GB de RAM como ponto inicial;
- 80 GB de disco, ajustado conforme anexos e histórico;
- IP fixo ou reserva DHCP;
- Docker Engine e Docker Compose Plugin.

## Primeira subida

```bash
cp .env.docker.example .env
nano .env
docker compose up -d --build
docker compose ps
curl http://localhost:8000/health
```

## Acesso na rede

Em outra máquina, use:

```text
http://IP_DA_VM:8000
```

No cliente Windows, informe esse mesmo endereço quando solicitado.

## SSMS

No SSMS de uma estação autorizada:

```text
Servidor: IP_DA_VM,1433
Autenticação: SQL Server Authentication
Login: flexportal (somente aplicação) ou um login administrativo separado
Banco: FlexImplantacao
```

Não use o login da aplicação para administração diária. Crie logins nominativos para administradores de banco e restrinja a porta 1433 por firewall aos computadores autorizados.

## Produção

Antes de liberar acesso externo:

- use HTTPS por reverse proxy;
- prefira VPN para a equipe externa;
- não exponha diretamente a porta 1433 à internet;
- configure backup do volume/banco;
- altere todas as senhas iniciais;
- configure DNS interno, por exemplo `implantacao.cavaguti.local`.
