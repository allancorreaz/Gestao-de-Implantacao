# Importação incremental do relatório Movidesk

A importação aceita uma única planilha XLSX ou CSV com as colunas padrão:

1. Número
2. Assunto
3. Responsável
4. Categoria
5. Urgência
6. Data da última ação
7. Status
8. Justificativa
9. Descrição do Ticket
10. Ações

## Chave do ticket

`Número` é a chave única dentro do projeto.

- número inexistente: cria o ticket;
- número existente: atualiza os campos atuais;
- nunca cria outro ticket com o mesmo número no mesmo projeto.

## Leitura da coluna Ações

O relatório pode enviar todas as ações concatenadas em uma única célula. O parser identifica o padrão:

```text
N - Ação criada por AUTOR em DD/MM/AAAA HH:MM
```

Para cada ação são extraídos:

- número externo da ação;
- autor;
- data e hora;
- organização quando identificável;
- conteúdo;
- tipo da movimentação.

A apresentação recebe quebras de parágrafo para saudações, frases, assinaturas, empresas, telefones, links e títulos. O texto original permanece preservado em `actions_snapshot`.

## Datas

- a data mais antiga das ações passa a ser `opened_at`;
- a data mais recente das ações, comparada com a coluna `Data da última ação`, passa a ser `updated_at`;
- a primeira ação é classificada como abertura.

## Deduplicação

Cada movimentação recebe um SHA-256 formado por:

```text
número do ticket + número da ação + autor + data + conteúdo
```

Ao reimportar:

- hash já existente: ação ignorada;
- hash novo: ação adicionada;
- dados atuais do ticket: atualizados;
- movimentações manuais: preservadas.

## Tickets importados em versões anteriores

Na primeira inicialização da versão 5, tickets com `actions_parser_version < 2` são reconstruídos automaticamente.

O sistema remove apenas movimentações originadas de importação antiga e mantém registros manuais.

## Ações públicas migradas

Quando uma ação contém outro histórico no formato `Ação pública`, o parser tenta separar:

- a mensagem de migração feita pelo atendente;
- a ação original, com autor e data próprios.

## Histórico da importação

Cada arquivo gera registro em `import_jobs` com:

- arquivo;
- formato;
- linhas lidas;
- tickets criados;
- tickets atualizados;
- ações criadas;
- ações ignoradas;
- erros;
- usuário;
- início e fim.
