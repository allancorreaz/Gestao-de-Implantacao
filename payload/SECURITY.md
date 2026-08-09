# Segurança

- Nunca publique `.env`, bancos locais, backups ou tokens.
- Troque a senha do administrador no primeiro acesso.
- Use HTTPS e VPN quando houver acesso fora da rede interna.
- Não exponha a porta 1433 do SQL Server à internet.
- Crie contas individuais; não compartilhe usuários.
- Consulte **Administração > Auditoria** para investigar alterações.
- Alterações diretas via SSMS são registradas em `database_change_audit` após a instalação dos triggers.

Vulnerabilidades devem ser comunicadas privadamente ao responsável técnico da Cavaguti, sem abertura de issue pública contendo dados sensíveis.
