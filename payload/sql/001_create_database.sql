:setvar DatabaseName "FlexImplantacao"
:setvar AppLogin "flexportal"
:setvar AppPassword "Troque_Esta_Senha_123!"

USE [master];
GO

IF DB_ID(N'$(DatabaseName)') IS NULL
BEGIN
    DECLARE @createDb nvarchar(max) = N'CREATE DATABASE ' + QUOTENAME(N'$(DatabaseName)') + N';';
    EXEC sys.sp_executesql @createDb;
END;
GO

IF NOT EXISTS (SELECT 1 FROM sys.sql_logins WHERE name = N'$(AppLogin)')
BEGIN
    DECLARE @createLogin nvarchar(max) =
        N'CREATE LOGIN ' + QUOTENAME(N'$(AppLogin)') +
        N' WITH PASSWORD = N''' + REPLACE(N'$(AppPassword)', '''', '''''') +
        N''', CHECK_POLICY = ON, CHECK_EXPIRATION = OFF;';
    EXEC sys.sp_executesql @createLogin;
END;
GO

USE [$(DatabaseName)];
GO

IF NOT EXISTS (SELECT 1 FROM sys.database_principals WHERE name = N'$(AppLogin)')
BEGIN
    DECLARE @createUser nvarchar(max) =
        N'CREATE USER ' + QUOTENAME(N'$(AppLogin)') +
        N' FOR LOGIN ' + QUOTENAME(N'$(AppLogin)') + N';';
    EXEC sys.sp_executesql @createUser;
END;
GO

IF NOT EXISTS (
    SELECT 1 FROM sys.database_role_members rm
    JOIN sys.database_principals r ON r.principal_id = rm.role_principal_id
    JOIN sys.database_principals m ON m.principal_id = rm.member_principal_id
    WHERE r.name = N'db_datareader' AND m.name = N'$(AppLogin)'
) ALTER ROLE [db_datareader] ADD MEMBER [$(AppLogin)];
IF NOT EXISTS (
    SELECT 1 FROM sys.database_role_members rm
    JOIN sys.database_principals r ON r.principal_id = rm.role_principal_id
    JOIN sys.database_principals m ON m.principal_id = rm.member_principal_id
    WHERE r.name = N'db_datawriter' AND m.name = N'$(AppLogin)'
) ALTER ROLE [db_datawriter] ADD MEMBER [$(AppLogin)];
IF NOT EXISTS (
    SELECT 1 FROM sys.database_role_members rm
    JOIN sys.database_principals r ON r.principal_id = rm.role_principal_id
    JOIN sys.database_principals m ON m.principal_id = rm.member_principal_id
    WHERE r.name = N'db_ddladmin' AND m.name = N'$(AppLogin)'
) ALTER ROLE [db_ddladmin] ADD MEMBER [$(AppLogin)];
GO

-- A aplicação usa UTC nos registros. Esta propriedade melhora previsibilidade.
ALTER DATABASE [$(DatabaseName)] SET RECOVERY SIMPLE;
ALTER DATABASE [$(DatabaseName)] SET AUTO_CLOSE OFF;
GO

PRINT N'Banco $(DatabaseName) e usuário de aplicação preparados com sucesso.';
GO
