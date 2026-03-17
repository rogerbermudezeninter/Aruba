# Instrucciones de Ejecución - Procesos Aruba

## Resumen

Hay **DOS procesos independientes** que se pueden ejecutar:

1. **`aruba_produccion.py`** - Proceso PRINCIPAL (Aruba Portal)
2. **`importar_xml_carpeta.py`** - Proceso SECUNDARIO (XMLs externos NO ARUBA)

---

## 1. Proceso Principal: `aruba_produccion.py`

### ¿Qué hace?
- Descarga facturas del **portal Aruba** (facturas electrónicas oficiales)
- Busca automáticamente las facturas de los **últimos 7 días**
- Importa a SQL Server
- Envía email con resumen

### ¿Cuándo ejecutarlo?
**Recomendación: Una vez al día, preferiblemente por la mañana**

Ejemplos de horarios:
- **08:00 AM** - Para capturar facturas del día anterior
- **09:00 AM** - Alternativa
- **10:00 AM** - Si prefieren más tarde

### ¿Cómo ejecutarlo?
```bash
python aruba_produccion.py
```

### Configuración en Task Scheduler:
- **Nombre**: `Importación Facturas Aruba`
- **Trigger**: Diario a las 08:00 AM
- **Programa**: `python.exe`
- **Argumentos**: `aruba_produccion.py`
- **Directorio de inicio**: `C:\ruta\donde\estan\los\scripts`

---

## 2. Proceso Secundario: `importar_xml_carpeta.py`

### ¿Qué hace?
- Lee XMLs desde la carpeta: `\\192.168.199.100\FilesERP\DocumentosProveedores70\NO ARUBA\PENDIENTES`
- Procesa facturas que **NO vienen del portal Aruba** (facturas externas)
- Si la importación es exitosa, mueve el XML a `IMPORTADOS`
- Si hay error, mueve el XML a `ERROR`
- Envía email en italiano indicando que NO son del portal Aruba

### ¿Cuándo ejecutarlo?
**Recomendación: Varias veces al día o cuando haya archivos pendientes**

Opciones:
- **Opción A**: Cada 2-4 horas (ej: 08:00, 12:00, 16:00, 20:00)
- **Opción B**: Cada hora durante horario laboral
- **Opción C**: Solo cuando haya archivos (verificar carpeta primero)

### ¿Cómo ejecutarlo?
```bash
python importar_xml_carpeta.py
```

### Configuración en Task Scheduler:
- **Nombre**: `Importación XML Externos (NO ARUBA)`
- **Trigger**: Cada 4 horas (o según necesidad)
- **Programa**: `python.exe`
- **Argumentos**: `importar_xml_carpeta.py`
- **Directorio de inicio**: `C:\ruta\donde\estan\los\scripts`

---

## Recomendación de Horarios

### Configuración Recomendada:

#### Proceso Principal (Aruba):
- **Horario**: 08:00 AM (diario)
- **Frecuencia**: 1 vez al día

#### Proceso Secundario (NO ARUBA):
- **Horario**: 08:00 AM, 12:00 PM, 16:00 PM, 20:00 PM
- **Frecuencia**: 4 veces al día

### ¿Por qué estos horarios?

1. **08:00 AM**: 
   - Proceso Aruba captura facturas del día anterior
   - Proceso NO ARUBA procesa cualquier XML pendiente de la noche anterior

2. **12:00 PM, 16:00 PM, 20:00 PM**:
   - Solo el proceso NO ARUBA (para procesar XMLs que lleguen durante el día)

---

## ¿Se ejecutan juntos o por separado?

**Respuesta: Son INDEPENDIENTES. Se pueden ejecutar:**
- ✅ **Juntos** (al mismo tiempo) - No hay problema, no se interfieren
- ✅ **Por separado** - También funciona perfectamente
- ✅ **En cualquier orden** - No importa el orden

**Nota importante**: Ambos procesos usan la misma base de datos SQL Server, pero el stored procedure `sp_FPA_BeginImport` maneja automáticamente las facturas duplicadas, así que no hay conflicto.

---

## Ejemplo de Configuración Completa

### Task Scheduler - Tarea 1: Aruba Principal
```
Nombre: Importación Facturas Aruba
Trigger: Diario a las 08:00
Acción: python.exe aruba_produccion.py
```

### Task Scheduler - Tarea 2: NO ARUBA
```
Nombre: Importación XML Externos (NO ARUBA)
Trigger: Cada 4 horas (08:00, 12:00, 16:00, 20:00)
Acción: python.exe importar_xml_carpeta.py
```

---

## Verificación

### ¿Cómo saber si funcionó?

1. **Proceso Aruba**:
   - Revisar email de resumen (si está configurado)
   - Verificar logs en `ArubaDownloader.log`
   - Consultar tabla `FPA_Cabecera` en SQL Server

2. **Proceso NO ARUBA**:
   - Revisar email de resumen (si está configurado)
   - Verificar que los XMLs se movieron de `PENDIENTES` a `IMPORTADOS`
   - Si hay errores, revisar carpeta `ERROR`

---

## Preguntas Frecuentes

### ¿Puedo ejecutar ambos procesos al mismo tiempo?
**Sí**, son completamente independientes y no se interfieren.

### ¿Qué pasa si ejecuto el proceso Aruba dos veces el mismo día?
**No pasa nada**. El stored procedure detecta facturas duplicadas y no las vuelve a importar.

### ¿El proceso NO ARUBA necesita ejecutarse si no hay archivos?
**No es necesario**, pero tampoco hace daño. Si no hay archivos, simplemente no procesa nada y no envía email.

### ¿Puedo cambiar los horarios?
**Sí**, ajusta los horarios según las necesidades del negocio. Lo importante es:
- Aruba: Al menos 1 vez al día
- NO ARUBA: Varias veces al día o cuando haya archivos pendientes

---

## Contacto

Para dudas o problemas, revisar:
- Logs: `ArubaDownloader.log`
- Emails de resumen (si están configurados)
- Tabla `FPA_Cabecera` en SQL Server
