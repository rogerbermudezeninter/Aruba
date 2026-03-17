# Script de Importación Automática de Facturas Aruba - Producción

## Descripción

Este script está diseñado para ejecutarse automáticamente en producción y procesar las facturas recibidas desde Aruba Fatturazione Elettronica.

## Características

- **Búsqueda automática**: Busca facturas de los últimos 7 días
- **Sin tracking local**: NO usa `DownloadedInvoices.txt` - el stored procedure `sp_FPA_BeginImport` maneja las facturas duplicadas
- **Importación automática**: Descarga e importa automáticamente a SQL Server
- **Gestión de documentos**: Copia todos los documentos (XML, PDF, attachments) a la red y los registra en la base de datos
- **Exclusión de ZIPs**: No descarga archivos .zip
- **Ejecución segura**: Se puede ejecutar diariamente sin problemas (no descarga duplicados)

## Archivos Principales

- `aruba_produccion.py` - Script principal para producción (SIEMPRE busca últimos 7 días)
- `aruba_downloader.py` - Cliente para la API de Aruba
- `fpa_importer.py` - Importador a SQL Server
- `email_notifier.py` - Módulo para enviar notificaciones por email
- `config.json` - Configuración (credenciales, rutas, email, etc.)

## Configuración

### 1. Archivo config.json

```json
{
  "username": "FEP.EN1NT3R2026",
  "password": "ENinter_2026",
  "download_path": "C:\\workspace\\Aruba\\DOCS",
  "is_production": true,
  "receiver_country": "IT",
  "receiver_vatcode": "01880020126",
  "sql_server": {
    "server": "192.168.199.196",
    "database": "ERPCompras",
    "username": "ErpCompras",
    "password": "vaQA8QxGx755Th6K"
  },
  "documents_network_path": "\\\\192.168.199.100\\FilesERP\\DocumentosProveedores70\\Facturas",
  "email": {
    "provider": "office365",
    "username": "tu_email@empresa.com",
    "password": "tu_password",
    "from_email": "tu_email@empresa.com",
    "to_emails": ["destinatario1@empresa.com", "destinatario2@empresa.com"]
  }
}
```

**Nota sobre configuración de email:**
- La sección `email` es opcional. Si no se configura, el script funcionará normalmente pero no enviará emails.
- Se soportan dos proveedores predefinidos: **Arsys** y **Office365**.

**Configuración con proveedor predefinido (recomendado):**

Para **Office365** (usa EmailSender365.exe):
```json
"email": {
  "provider": "office365",
  "username": "tu_email@empresa.com",
  "password": "tu_password_app",  // Contraseña de aplicación
  "from_email": "tu_email@empresa.com",
  "to_emails": ["destinatario1@empresa.com", "destinatario2@empresa.com"],
  "cc_emails": ["copia@empresa.com"],  // Opcional: destinatarios en copia
  "language": "it"  // Opcional: "es" (español) o "it" (italiano). Por defecto: "es"
}
```

**Nota importante para Office365:**
- Requiere que `EmailSender365.exe` esté disponible en `s:\EmailSender365.exe`
- Usa contraseña de aplicación (no la contraseña normal de la cuenta)
- El ejecutable maneja la autenticación con Microsoft Graph API
- Soporta idiomas: español (`"es"`) e italiano (`"it"`)

Para **Arsys**:
```json
"email": {
  "provider": "arsys",
  "username": "tu_email@tudominio.com",
  "password": "tu_password",
  "from_email": "tu_email@tudominio.com",
  "to_emails": ["destinatario1@empresa.com", "destinatario2@empresa.com"]
}
```

**Configuración manual (avanzado):**
Si necesitas usar otro servidor SMTP, puedes configurarlo manualmente:
```json
"email": {
  "smtp_server": "smtp.tu-servidor.com",
  "smtp_port": 587,
  "username": "tu_email@empresa.com",
  "password": "tu_password",
  "from_email": "tu_email@empresa.com",
  "to_emails": ["destinatario1@empresa.com"],
  "use_tls": true
}
```

- `to_emails` puede ser un array de emails o un string separado por comas.
- Si usas `provider`, no necesitas especificar `smtp_server`, `smtp_port` ni `use_tls` (se configuran automáticamente).

### 2. Instalación de Dependencias

```bash
pip install requests pyodbc pymssql
```

O usando el archivo requirements.txt:

```bash
pip install -r requirements.txt
```

## Ejecución

### Ejecución Manual

```bash
python aruba_produccion.py
```

### Verificación Previa

Antes de ejecutar en producción, se recomienda ejecutar el script de prueba:

```bash
python test_produccion.py
```

Este script verifica:
- Que todos los módulos se pueden importar
- Que la configuración es correcta
- Que la conexión a Aruba funciona
- Que la conexión a SQL Server funciona
- Que las rutas están accesibles

### Ejecución Automática (Task Scheduler)

1. Abrir **Task Scheduler** en Windows
2. Crear una nueva tarea básica
3. Configurar:
   - **Nombre**: Importación Facturas Aruba
   - **Trigger**: Diario (o según necesidad)
   - **Acción**: Iniciar un programa
   - **Programa**: `python.exe`
   - **Argumentos**: `aruba_produccion.py`
   - **Iniciar en**: Ruta del directorio del script (ej: `C:\workspace\Aruba`)

### Ejecución como Servicio (Opcional)

Para ejecutar como servicio de Windows, se puede usar herramientas como:
- NSSM (Non-Sucking Service Manager)
- pywin32 con win32serviceutil

## Funcionamiento

1. **Búsqueda**: Busca facturas de los últimos 7 días en ventanas de 2 días (límite de la API)
2. **Descarga**: Descarga todas las facturas encontradas:
   - XML firmado (si está disponible)
   - XML sin firmar
   - PDF
   - Attachments (excluyendo .zip)
3. **Importación**: Importa el XML a SQL Server usando los stored procedures
4. **Control de duplicados**: El stored procedure `sp_FPA_BeginImport` maneja las facturas duplicadas automáticamente
5. **Documentos**: Copia todos los documentos a la red y los registra en `FPA_Documento`

**Nota importante**: Este script NO usa `DownloadedInvoices.txt`. Se puede ejecutar diariamente sin problemas ya que el stored procedure evita importar facturas duplicadas.

## Estructura de Carpetas

```
DOCS/
  └── IT12345678901_ABC123/
      ├── IT12345678901_ABC123.xml      (XML sin firmar)
      ├── IT12345678901_ABC123.xml.p7m  (XML firmado, si aplica)
      ├── IT12345678901_ABC123.pdf      (PDF)
      └── attachment.pdf                (Attachments, si aplica)
```

## Logs

Los logs se guardan en:
- `ArubaDownloader.log` - Logs del descargador
- Salida en consola con resumen de la ejecución

## Monitoreo

El script muestra un resumen al final:
- Total de facturas encontradas
- Facturas descargadas
- Facturas importadas a SQL Server
- Facturas ya importadas (sin cambios, manejadas por el stored procedure)

### Notificaciones por Email

Si la configuración de email está presente en `config.json`, el script enviará automáticamente un email al finalizar con:
- Resumen de estadísticas
- Lista de facturas nuevas importadas
- Fecha y hora de ejecución

El email se envía en formato HTML y texto plano, incluyendo detalles de cada factura nueva procesada.

## Notas Importantes

- El script SIEMPRE busca los últimos 7 días
- El script respeta el límite de la API de Aruba (máximo 2 días por búsqueda)
- NO usa el archivo `DownloadedInvoices.txt` - el stored procedure maneja duplicados
- Los archivos .zip se excluyen automáticamente
- Se puede ejecutar diariamente sin problemas (no descarga duplicados gracias al stored procedure)

## Solución de Problemas

### Error de autenticación
- Verificar credenciales en `config.json`
- Verificar que `is_production` esté en `true` para producción

### Error de conexión SQL
- Verificar que el servidor SQL esté accesible
- Verificar credenciales en `config.json`

### Error de red
- Verificar que la ruta de red `documents_network_path` sea accesible
- Verificar permisos de escritura

## Contacto

Para problemas o consultas, revisar los logs en `ArubaDownloader.log`
