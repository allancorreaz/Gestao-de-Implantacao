:setvar DatabaseName "FlexImplantacao"
USE [$(DatabaseName)];
GO

CREATE OR ALTER VIEW dbo.vw_PortalUsuarios
AS
SELECT
    u.id,
    u.username,
    u.full_name,
    u.email,
    u.role,
    u.organization,
    u.active,
    u.must_change_password,
    u.created_at,
    u.updated_at,
    u.last_login_at,
    u.last_login_ip,
    u.failed_login_count
FROM dbo.users AS u;
GO

CREATE OR ALTER VIEW dbo.vw_TarefasAbertas
AS
SELECT
    t.id,
    t.title,
    t.status,
    t.priority,
    t.impact,
    t.due_date,
    t.blocks_go_live,
    m.name AS module_name,
    u.full_name AS responsible_name,
    t.created_at,
    t.updated_at
FROM dbo.tasks AS t
LEFT JOIN dbo.modules AS m ON m.id = t.module_id
LEFT JOIN dbo.users AS u ON u.id = t.responsible_id
WHERE t.status NOT IN (N'CONCLUIDA', N'CANCELADA');
GO

CREATE OR ALTER VIEW dbo.vw_TicketsAbertos
AS
SELECT
    tk.id,
    tk.ticket_number,
    tk.title,
    tk.status,
    tk.urgency,
    tk.waiting_on,
    tk.movidesk_owner,
    tk.opened_at,
    tk.updated_at,
    tk.due_date,
    tk.blocks_go_live,
    m.name AS module_name,
    st.stage_number,
    st.name AS stage_name
FROM dbo.tickets AS tk
LEFT JOIN dbo.modules AS m ON m.id = tk.module_id
LEFT JOIN dbo.implementation_stages AS st ON st.id = tk.stage_id
WHERE tk.status NOT IN (N'RESOLVIDO', N'FECHADO', N'CANCELADO');
GO

CREATE OR ALTER VIEW dbo.vw_AuditoriaRecente
AS
SELECT TOP (10000)
    id,
    table_name,
    operation,
    login_name,
    host_name,
    app_name,
    changed_at,
    inserted_json,
    deleted_json
FROM dbo.database_change_audit
ORDER BY changed_at DESC;
GO
