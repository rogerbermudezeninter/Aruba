# Descargador de Facturas Aruba (Python)

Versión en Python del descargador de facturas recibidas desde Aruba Fatturazione Elettronica.

## Características

- ✅ Conexión automática a la API de Aruba
- ✅ Autenticación con gestión de tokens (renovación automática)
- ✅ Descarga de facturas recibidas que no hayan sido descargadas previamente
- ✅ Descarga de documentos asociados (factura firmada, sin firmar, ZIP con notificaciones, PDF)
- ✅ Almacenamiento organizado por carpetas
- ✅ Sistema de logging completo
- ✅ Evita descargas duplicadas
- ✅ Manejo de paginación automático

## Requisitos

- Python 3.7 o superior
- Librerías: `requests`, `urllib3`

## Instalación

1. Instalar las dependencias:
```bash
pip install -r requirements.txt
```

O instalar manualmente:
```bash
pip install requests urllib3
```

## Configuración

### Opción 1: Archivo de configuración (recomendado)

1. Copiar `config.json.example` a `config.json`:
```bash
cp config.json.example config.json
```

2. Editar `config.json` con tus credenciales:
```json
{
  "username": "PREMIUM800000003111",
  "password": "Fatturaelet26!",
  "download_path": "",
  "is_production": true
}
```

- `username`: Tu usuario de Aruba
- `password`: Tu contraseña de Aruba
- `download_path`: Ruta donde guardar las facturas (vacío = `./DOCS`)
- `is_production`: `true` para producción, `false` para demo

### Opción 2: Entrada interactiva

Si no existe `config.json` o los campos están vacíos, el programa pedirá las credenciales.

## Uso

### Ejecución normal

```bash
python aruba_downloader.py
```

### Prueba de conexión

Para probar la conexión sin descargar facturas:

```bash
python test_aruba_downloader.py tu_usuario tu_password production
```

O para ambiente demo:
```bash
python test_aruba_downloader.py tu_usuario tu_password demo
```

## Estructura de Archivos Descargados

Las facturas se guardan en la siguiente estructura:

```
DOCS/
  ├── [ID_Factura_1]/
  │   ├── [filename].xml.p7m          (factura firmada)
  │   ├── [filename].xml              (factura sin firmar)
  │   ├── [filename].pdf              (PDF de la factura, si está disponible)
  │   └── [filename].zip              (ZIP con factura y notificaciones)
  ├── [ID_Factura_2]/
  │   └── ...
  └── ...
```

## Ejecución Automática

### Windows (Programador de Tareas)

1. Abrir el Programador de Tareas de Windows
2. Crear una tarea básica
3. Configurar para ejecutarse diariamente
4. Programa/script: `python` (o ruta completa a python.exe)
5. Agregar argumentos: `C:\ruta\al\aruba_downloader.py`
6. Iniciar en: Directorio donde está el script

### Linux/Mac (Cron)

Agregar a crontab para ejecutar diariamente a las 2 AM:

```bash
crontab -e
```

Agregar línea:
```
0 2 * * * /usr/bin/python3 /ruta/al/aruba_downloader.py >> /ruta/al/log.txt 2>&1
```

## Logs

El programa genera un archivo de log `ArubaDownloader.log` con información sobre:
- Fechas y horas de ejecución
- Autenticación
- Búsqueda de facturas
- Descarga de archivos
- Errores encontrados

## Control de Facturas Descargadas

El programa mantiene un archivo `DownloadedInvoices.txt` que contiene la lista de IDs de facturas ya descargadas. Esto evita descargas duplicadas.

## Verificación y Diagnóstico

### Script de Verificación

Si el programa tarda mucho o no descarga facturas, puedes usar el script de verificación para diagnosticar el problema:

```bash
python verificar_aruba.py
```

Este script te permitirá:
- ✅ Verificar que la autenticación funciona correctamente
- ✅ Probar la búsqueda de facturas
- ✅ Identificar si faltan parámetros obligatorios (como `receiverCountry` para cuentas Premium)
- ✅ Ver cuántas facturas hay disponibles

### Configuración para Cuentas Premium

Si tu cuenta es Premium, necesitarás agregar los siguientes parámetros a tu `config.json`:

```json
{
  "username": "tu_usuario_aruba",
  "password": "tu_contraseña_aruba",
  "download_path": "",
  "is_production": true,
  "receiver_country": "IT",
  "receiver_vatcode": "12345678901"
}
```

- `receiver_country`: Código de país del receptor (ej: "IT" para Italia, "ES" para España)
- `receiver_vatcode`: Partita IVA o VAT Code del receptor

Si no proporcionas estos valores y tu cuenta los requiere, verás un error como:
```
Parametro obbligatorio. (Parameter 'receiverCountry')
```

## Solución de Problemas

### Error de autenticación
- Verificar que las credenciales sean correctas
- Verificar que la conexión a Internet funcione
- Si estás en demo, asegúrate de que `is_production=false`

### No se descargan facturas
- **Ejecutar el script de verificación**: `python verificar_aruba.py`
- Verificar el log (`ArubaDownloader.log`) para ver si hay facturas disponibles
- Verificar que las fechas de búsqueda sean correctas
- Verificar que haya espacio en disco
- **Si tienes cuenta Premium**: Asegúrate de tener `receiver_country` y `receiver_vatcode` en tu `config.json`

### Error de módulos faltantes
```bash
pip install requests urllib3
```

### Error de SSL
- Verificar que el sistema tenga certificados SSL actualizados
- En algunos casos puede ser necesario actualizar Python

## Diferencias con la versión Delphi

- Usa `requests` en lugar de `TIdHTTP`
- Manejo más sencillo de JSON con la librería estándar
- Mejor manejo de errores HTTP
- Mismo comportamiento y funcionalidades

## Notas Técnicas

- El programa utiliza la API v2 de Aruba Fatturazione Elettronica
- Las facturas se descargan en formato Base64 y se decodifican automáticamente
- El programa descarga tanto el archivo firmado (.p7m) como el sin firmar (.xml)
- El programa descarga el PDF de la factura si está disponible (requiere que la factura tenga PDF generado)
- El ZIP incluye la factura y todas las notificaciones asociadas
- Los tokens se renuevan automáticamente cuando expiran (30 minutos)

## Licencia

Este programa es proporcionado "tal cual" sin garantías.

