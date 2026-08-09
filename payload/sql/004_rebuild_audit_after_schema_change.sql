:setvar DatabaseName "FlexImplantacao"
USE [$(DatabaseName)];
GO
EXEC dbo.usp_RebuildPortalAuditTriggers;
GO
