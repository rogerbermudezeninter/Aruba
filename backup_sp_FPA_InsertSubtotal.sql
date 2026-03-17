-- =============================================
-- Script para hacer BACKUP del stored procedure actual
-- Ejecutar ANTES de modificar sp_FPA_InsertSubtotal
-- =============================================

USE ERPCompras;
GO

-- Generar script de respaldo del stored procedure actual
-- Este script guarda la definición actual en una tabla temporal
-- para poder restaurarla si es necesario

IF OBJECT_ID('tempdb..#SP_Backup') IS NOT NULL
    DROP TABLE #SP_Backup;
GO

CREATE TABLE #SP_Backup (
    BackupDate DATETIME DEFAULT GETDATE(),
    SP_Name NVARCHAR(128),
    SP_Definition NVARCHAR(MAX)
);
GO

-- Obtener la definición del stored procedure
INSERT INTO #SP_Backup (SP_Name, SP_Definition)
SELECT 
    'sp_FPA_InsertSubtotal',
    OBJECT_DEFINITION(OBJECT_ID('sp_FPA_InsertSubtotal'));
GO

-- Mostrar el backup
SELECT 
    BackupDate,
    SP_Name,
    SP_Definition
FROM #SP_Backup;
GO

PRINT '';
PRINT '=============================================';
PRINT 'BACKUP del stored procedure guardado.';
PRINT 'Si necesitas restaurarlo, copia el contenido de SP_Definition';
PRINT 'y ejecútalo con CREATE PROCEDURE en lugar de ALTER PROCEDURE.';
PRINT '=============================================';
GO
