# Importador de Facturas FPA a SQL Server

Este módulo permite importar automáticamente las facturas XML descargadas de Aruba a tu base de datos SQL Server, replicando la funcionalidad del código Delphi.

## Características

- ✅ Parseo completo de XMLs FatturaPA (versión 1.2)
- ✅ Importación de cabeceras, líneas, subtotales, pagos, DDTs y referencias
- ✅ Guardado de documentos (XML, PDF, attachments) en base de datos
- ✅ Soporte para pyodbc y pymssql
- ✅ Transacciones para garantizar integridad de datos
- ✅ Logging detallado de operaciones

## Requisitos

1. **Python 3.7+**
2. **Librerías Python**:
   ```bash
   pip install -r requirements.txt
   ```
   Esto instalará:
   - `requests` (para descargar facturas)
   - `pyodbc` (para conectar a SQL Server)

3. **Driver ODBC para SQL Server**:
   - Windows: Generalmente ya está instalado
   - Linux/Mac: Instalar según tu distribución
   - Ver: https://docs.microsoft.com/en-us/sql/connect/odbc/download-odbc-driver-for-sql-server

4. **Stored Procedures en SQL Server**:
   El módulo requiere que existan los siguientes stored procedures en tu base de datos:
   - `sp_FPA_BeginImport`
   - `sp_FPA_UpsertCabecera`
   - `sp_FPA_InsertLinea`
   - `sp_FPA_InsertSubtotal`
   - `sp_FPA_InsertPago`
   - `sp_FPA_InsertDDT`
   - `sp_FPA_InsertDDT_Line`
   - `sp_FPA_Subtotal_MapLinesByInvoice`
   - `sp_FPA_EndImport`
   - `sp_FPA_InsertDocumento`

## Configuración

### 1. Configurar `config.json`

Edita `config.json` y agrega la sección `sql_server`:

```json
{
  "username": "tu_usuario_aruba",
  "password": "tu_contraseña_aruba",
  "is_production": true,
  "receiver_country": "IT",
  "receiver_vatcode": "12345678901",
  "sql_server": {
    "connection_string": "",
    "server": "tu_servidor_sql",
    "database": "tu_base_datos",
    "username": "tu_usuario_sql",
    "password": "tu_contraseña_sql"
  }
}
```

**Opciones de conexión:**

**Opción 1: Connection String (recomendado)**
```json
"sql_server": {
  "connection_string": "DRIVER={ODBC Driver 17 for SQL Server};SERVER=servidor;DATABASE=basedatos;UID=usuario;PWD=contraseña"
}
```

**Opción 2: Parámetros individuales**
```json
"sql_server": {
  "server": "servidor",
  "database": "basedatos",
  "username": "usuario",
  "password": "contraseña"
}
```

## Uso

### Opción 1: Descargar e Importar Automáticamente

Ejecuta el script que descarga facturas de Aruba e importa automáticamente:

```bash
python aruba_download_and_import.py
```

Este script:
1. Descarga facturas nuevas de Aruba
2. Busca XMLs descargados
3. Importa cada XML a SQL Server
4. Guarda documentos asociados (PDFs, attachments)

### Opción 2: Importar un XML Específico

Si ya tienes un XML descargado y solo quieres importarlo:

```bash
python importar_xml.py DOCS/IT12345678901_ABC123/IT12345678901_ABC123.xml
```

### Opción 3: Usar el Módulo en tu Código

```python
from fpa_importer import FPAImporter
from pathlib import Path

# Crear importador
importer = FPAImporter(
    server="tu_servidor",
    database="tu_base_datos",
    username="tu_usuario",
    password="tu_contraseña"
)

# Importar XML
xml_path = Path("ruta/al/archivo.xml")
if importer.import_xml(xml_path):
    print("Importación exitosa")
    
    # Guardar documentos
    folder_path = xml_path.parent
    importer.save_documents_for_file(xml_path.name, folder_path)
```

## Estructura de Datos Importados

El importador procesa y guarda:

### Cabecera (sp_FPA_UpsertCabecera)
- Datos generales del documento (tipo, número, fecha, importe)
- Datos de transmisión (IdTrasmittente, ProgressivoInvio, etc.)
- Datos del cedente (empresa emisora)
- Datos del cessionario (empresa receptora)
- Causales y referencias

### Líneas (sp_FPA_InsertLinea)
- Descripción, cantidad, precios
- IVA, naturaleza
- Códigos de artículo
- Descuentos/mayoraciones
- Otros datos gestionales

### Subtotales (sp_FPA_InsertSubtotal)
- Resúmenes de IVA por aliquota
- Imponibles e impuestos

### Pagos (sp_FPA_InsertPago)
- Condiciones de pago
- Detalles de pago (modalidad, IBAN, fechas, etc.)

### DDTs (sp_FPA_InsertDDT)
- Números y fechas de DDT
- Relación con líneas de factura

### Documentos (sp_FPA_InsertDocumento)
- XML (firmado y sin firmar)
- PDF
- Attachments (allegati)

## Logging

El importador genera logs detallados de todas las operaciones:

```
2025-01-XX XX:XX:XX - INFO - Iniciando importación de: IT12345678901_ABC123.xml
2025-01-XX XX:XX:XX - INFO - Ejecutando sp_FPA_BeginImport
2025-01-XX XX:XX:XX - INFO - Ejecutando sp_FPA_EndImport con 1 facturas
2025-01-XX XX:XX:XX - INFO - Importación completada: IT12345678901_ABC123.xml
```

## Manejo de Errores

- Si hay un error durante la importación, se hace rollback de toda la transacción
- Los errores se registran en los logs con detalles
- El programa continúa con el siguiente XML si hay múltiples archivos

## Notas Importantes

1. **Stored Procedures**: Asegúrate de que los stored procedures existan y tengan la misma firma que espera el código. Si tus SPs tienen parámetros diferentes, necesitarás ajustar el código en `fpa_importer.py`.

2. **Namespaces XML**: El parser maneja automáticamente diferentes namespaces de FatturaPA, pero si encuentras problemas con XMLs específicos, puedes ajustar la lógica de parsing.

3. **Transacciones**: Cada archivo XML se importa en una transacción separada. Si un XML falla, no afecta a los demás.

4. **Documentos**: Los documentos se guardan en base64 en la tabla de documentos. Asegúrate de que `sp_FPA_InsertDocumento` maneje correctamente este formato.

## Solución de Problemas

### Error: "No module named 'pyodbc'"
```bash
pip install pyodbc
```

### Error: "Driver not found"
Instala el driver ODBC para SQL Server según tu sistema operativo.

### Error: "Login failed for user"
Verifica las credenciales en `config.json`.

### Error: "Could not find stored procedure"
Verifica que todos los stored procedures existan en tu base de datos.

## Soporte

Si encuentras problemas o necesitas ajustar el código para tus stored procedures específicos, revisa:
- `fpa_importer.py`: Lógica de parsing e importación
- `aruba_download_and_import.py`: Script principal de descarga e importación
- `importar_xml.py`: Script simple para importar un XML


