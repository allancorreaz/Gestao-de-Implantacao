# Instalador Windows com InstallForge

O InstallForge empacota o **cliente Windows** do portal. O cliente não contém o banco nem o servidor: ele testa a conexão e abre o endereço central no navegador.

## Preparação automática

No PowerShell, a partir da raiz do projeto:

```powershell
.\client\build_launcher.ps1
.\installer\prepare_payload.ps1
```

## Criar uma vez o projeto `.ifp`

1. Abra o InstallForge.
2. Produto: `Centro de Controle da Implantação`.
3. Empresa: `Cavaguti`.
4. Versão: use a versão registrada em `VERSION`.
5. Em **Setup > Files**, adicione todo o conteúdo de `installer\payload`.
6. Caminho padrão: `<ProgramFiles>\Cavaguti\CentroControleImplantacao\`.
7. Ative o desinstalador.
8. Crie atalhos no Desktop e Menu Iniciar apontando para `<InstallPath>\CentroControleImplantacao.exe`.
9. Salve como `installer\CentroControleImplantacao.ifp`.

Depois disso, novos instaladores podem ser produzidos por linha de comando:

```powershell
.\installer\build_installforge.ps1
```

O endereço do servidor fica em `client_config.json` ao lado do executável e também pode ser alterado pela própria tela do cliente caso o servidor não responda.
