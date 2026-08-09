# Relatório Técnico — Versão 5.0.0

## Solicitação atendida

A versão foi criada para corrigir a apresentação dos textos dos tickets, separar as movimentações, identificar quem falou, usar a primeira movimentação como data de criação e permitir anexos de qualquer formato.

## Diagnóstico

O relatório Movidesk concentra todas as ações em uma única célula. As ações aparecem separadas por uma sequência de hífens e pelo marcador:

```text
N - Ação criada por AUTOR em DD/MM/AAAA HH:MM
```

A versão anterior procurava separadores associados a quebras de linha. Como o Excel removia essas quebras, todas as ações eram tratadas como uma única movimentação. Além disso, o responsável atual do ticket era usado como autor de todo o histórico.

## Correção aplicada

- novo parser independente de quebra de linha;
- captura do autor de cada marcador;
- captura do número da ação;
- captura da data individual;
- corpo limitado até o próximo marcador;
- formatação do texto;
- tratamento de ação pública migrada;
- hash individual;
- reconstrução automática do histórico antigo;
- preservação de movimentações manuais.

## Regra de datas

- `opened_at`: menor data encontrada nas ações;
- `updated_at`: maior data entre ações e coluna de última ação;
- movimentação sem data: usa data de última ação ou horário de importação;
- primeira movimentação: classificada como abertura.

## Anexos

Implementado:

- upload múltiplo;
- qualquer extensão;
- limite configurável;
- nome interno aleatório;
- hash SHA-256;
- pasta privada;
- download autenticado;
- vínculo opcional com ação;
- auditoria de upload e download;
- exportação de metadados.

## Arquivos alterados

- `app/services.py`;
- `app/models.py`;
- `app/migrations.py`;
- `app/main.py`;
- `app/templates/ticket_detail.html`;
- `app/static/styles.css`;
- `app/exports.py`;
- `.env.example`;
- `.gitignore`;
- `README.md`;
- `CHANGELOG.md`;
- `VERSION`.

## Testes executados

```text
4 passed
```

Cenários:

- ações sem quebras;
- autores diferentes;
- ação pública migrada;
- histórico antigo compactado;
- preservação de registro manual;
- primeira ação como abertura;
- armazenamento e hash de anexo.

## Limitações conhecidas

- organização é preenchida somente quando há evidência clara no autor ou assinatura;
- arquivos não recebem antivírus próprio do aplicativo, dependendo da proteção do servidor;
- não existe pré-visualização de todos os formatos;
- anexos são armazenados no sistema de arquivos, exigindo backup separado;
- o evento `on_event` do FastAPI gera aviso de depreciação, mas continua funcional nesta versão.

## Próximas melhorias recomendadas

- antivírus/varredura automática de arquivos;
- OCR opcional para documentos;
- visualização de PDF e imagens;
- versionamento de anexos;
- classificação de autores por cadastro de organizações;
- migração de startup para lifespan do FastAPI;
- cobertura de testes das rotas HTTP completas.
