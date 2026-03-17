# Instrucciones para corregir el problema de subtotales

## Problema
El stored procedure `sp_FPA_InsertSubtotal` está agrupando subtotales con la misma `AliquotaIVA` y `Natura`, causando que solo se guarden 2 subtotales en lugar de los 4 que tiene el XML.

## Solución

### Paso 1: Hacer backup del stored procedure actual (opcional pero recomendado)
```sql
-- Ejecutar: backup_sp_FPA_InsertSubtotal.sql
```

### Paso 2: Modificar el stored procedure
```sql
-- Ejecutar: fix_sp_FPA_InsertSubtotal.sql
```

Este script modifica el stored procedure para que:
- Inserte TODOS los subtotales sin agrupar
- Permita múltiples subtotales con la misma `AliquotaIVA` y `Natura`
- Cada subtotal se diferencia por `RiferimentoNormativo` u otros campos

### Paso 3: Recapturar la factura
Después de ejecutar el script SQL, recaptura la factura `IT01961900246_fPqUr.xml`:

```bash
python recapturar_xml.py IT01961900246_fPqUr.xml
```

O usando el importador directo:

```bash
python importar_xml.py DOCS/IT01961900246_fPqUr/IT01961900246_fPqUr.xml
```

### Paso 4: Verificar
Ejecuta el script de verificación:

```bash
python verificar_subtotales.py
```

Deberías ver que ahora hay 4 subtotales en la base de datos, coincidiendo con el XML.

## Notas
- El stored procedure modificado hace un INSERT directo sin verificar duplicados
- Esto permite múltiples subtotales con la misma `AliquotaIVA` y `Natura`
- Si necesitas revertir los cambios, usa el backup generado en el Paso 1
