# Atualização automatizada para V7.2.0

Não é necessário criar pastas manualmente.

1. Pare o portal com `Ctrl + C`.
2. Extraia este ZIP em qualquer local temporário.
3. Execute `aplicar_atualizacao_v72.bat`.
4. Confira o caminho da instalação atual.
5. O atualizador informará a versão atual e perguntará se pode criar o backup e atualizar.

O próprio instalador criará:

- `backup/atualizacoes/V<versão anterior>/backup_<data_hora>`;
- `updates/V7.2.0/<data_hora>`;
- opção para instalar o backup diário às 20h.

O banco, usuários, tickets, tarefas, anexos e `.env` são preservados.
