# Relatório técnico — versão 6.0.0

## Alterações

- Centralização de todas as importações, exportações e modelos em **Importar / exportar dados**.
- Inclusão dos tickets Movidesk na central única, mantendo UPSERT incremental por número.
- Remoção dos atalhos dispersos da tela de tickets.
- Renderização estruturada de textos sem alterar o conteúdo original armazenado.
- Detecção visual de respostas originadas por e-mail.
- Botão permanente para abrir o Movidesk e procurar o número do ticket.
- Aviso na visão executiva sobre a Central de Ajuda/Base de Conhecimento da Flex Smart.
- Explicação auditável do cálculo do percentual da implantação.

## Regra do percentual

Cada atividade oficial aplicável tem valor derivado de evidência operacional:

- não iniciada: 0%;
- iniciada ou com ticket vinculado: 50%;
- executada e aguardando aprovação: 90%;
- aprovada: 100%;
- não aplicável: excluída do denominador;
- bloqueador aberto: etapa marcada como bloqueada.

O percentual do projeto é a média das etapas oficiais aplicáveis. Nenhum usuário informa diretamente o percentual geral.
