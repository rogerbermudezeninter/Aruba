-- Script para verificar el stored procedure sp_FPA_InsertSubtotal
-- y ver si tiene lógica de agrupación o restricciones únicas

-- Verificar si hay restricción única en FPA_Subtotal
SELECT 
    i.name AS IndexName,
    i.type_desc AS IndexType,
    i.is_unique,
    STRING_AGG(c.name, ', ') WITHIN GROUP (ORDER BY ic.key_ordinal) AS Columns
FROM sys.indexes i
INNER JOIN sys.index_columns ic ON i.object_id = ic.object_id AND i.index_id = ic.index_id
INNER JOIN sys.columns c ON ic.object_id = c.object_id AND ic.column_id = c.column_id
WHERE i.object_id = OBJECT_ID('FPA_Subtotal')
    AND i.is_primary_key = 0
    AND i.is_unique = 1
GROUP BY i.name, i.type_desc, i.is_unique
ORDER BY i.name;

-- Ver estructura de la tabla
SELECT 
    c.name AS ColumnName,
    t.name AS DataType,
    c.is_nullable,
    c.max_length
FROM sys.columns c
INNER JOIN sys.types t ON c.user_type_id = t.user_type_id
WHERE c.object_id = OBJECT_ID('FPA_Subtotal')
ORDER BY c.column_id;
