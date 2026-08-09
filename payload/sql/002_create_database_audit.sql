:setvar DatabaseName "FlexImplantacao"
USE [$(DatabaseName)];
GO

IF OBJECT_ID(N'dbo.database_change_audit', N'U') IS NULL
BEGIN
    CREATE TABLE dbo.database_change_audit
    (
        id              int IDENTITY(1,1) NOT NULL CONSTRAINT PK_database_change_audit PRIMARY KEY,
        table_name      nvarchar(128) NOT NULL,
        operation       nvarchar(20) NOT NULL,
        login_name      nvarchar(256) NOT NULL CONSTRAINT DF_dca_login DEFAULT N'',
        host_name       nvarchar(256) NOT NULL CONSTRAINT DF_dca_host DEFAULT N'',
        app_name        nvarchar(256) NOT NULL CONSTRAINT DF_dca_app DEFAULT N'',
        changed_at      datetime2(6) NOT NULL CONSTRAINT DF_dca_date DEFAULT SYSUTCDATETIME(),
        inserted_json   nvarchar(max) NOT NULL CONSTRAINT DF_dca_inserted DEFAULT N'',
        deleted_json    nvarchar(max) NOT NULL CONSTRAINT DF_dca_deleted DEFAULT N''
    );
    CREATE INDEX IX_database_change_audit_changed_at ON dbo.database_change_audit(changed_at DESC);
    CREATE INDEX IX_database_change_audit_table_name ON dbo.database_change_audit(table_name);
END;
GO

CREATE OR ALTER PROCEDURE dbo.usp_RebuildPortalAuditTriggers
AS
BEGIN
    SET NOCOUNT ON;

    DECLARE @schema sysname, @table sysname, @trigger sysname, @sql nvarchar(max);
    DECLARE table_cursor CURSOR LOCAL FAST_FORWARD FOR
        SELECT s.name, t.name
        FROM sys.tables t
        INNER JOIN sys.schemas s ON s.schema_id = t.schema_id
        WHERE s.name = N'dbo'
          AND t.is_ms_shipped = 0
          AND t.name NOT IN (N'database_change_audit', N'audit_logs', N'import_jobs', N'alembic_version');

    OPEN table_cursor;
    FETCH NEXT FROM table_cursor INTO @schema, @table;

    WHILE @@FETCH_STATUS = 0
    BEGIN
        SET @trigger = N'trg_audit_' + LEFT(REPLACE(@table, N']', N''), 100);
        SET @sql = N'
CREATE OR ALTER TRIGGER ' + QUOTENAME(@schema) + N'.' + QUOTENAME(@trigger) + N'
ON ' + QUOTENAME(@schema) + N'.' + QUOTENAME(@table) + N'
AFTER INSERT, UPDATE, DELETE
AS
BEGIN
    SET NOCOUNT ON;
    DECLARE @operation nvarchar(20) =
        CASE
            WHEN EXISTS (SELECT 1 FROM inserted) AND EXISTS (SELECT 1 FROM deleted) THEN N''UPDATE''
            WHEN EXISTS (SELECT 1 FROM inserted) THEN N''INSERT''
            ELSE N''DELETE''
        END;

    INSERT dbo.database_change_audit
    (
        table_name, operation, login_name, host_name, app_name,
        changed_at, inserted_json, deleted_json
    )
    VALUES
    (
        N''' + REPLACE(@table, '''', '''''') + N''',
        @operation,
        COALESCE(ORIGINAL_LOGIN(), SUSER_SNAME(), N''''),
        COALESCE(HOST_NAME(), N''''),
        COALESCE(APP_NAME(), N''''),
        SYSUTCDATETIME(),
        COALESCE((SELECT * FROM inserted FOR JSON PATH, INCLUDE_NULL_VALUES), N''''),
        COALESCE((SELECT * FROM deleted FOR JSON PATH, INCLUDE_NULL_VALUES), N'''')
    );
END;';
        EXEC sys.sp_executesql @sql;
        FETCH NEXT FROM table_cursor INTO @schema, @table;
    END;

    CLOSE table_cursor;
    DEALLOCATE table_cursor;
END;
GO

EXEC dbo.usp_RebuildPortalAuditTriggers;
GO
PRINT N'Triggers de auditoria reconstruídos.';
GO
