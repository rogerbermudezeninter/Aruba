# Descargador de Facturas Aruba

Programa en Delphi para descargar automáticamente las facturas recibidas desde Aruba Fatturazione Elettronica.

## Características

- Se conecta a la API de Aruba diariamente
- Descarga automáticamente las facturas recibidas que no hayan sido descargadas previamente
- Descarga los documentos asociados (factura firmada, sin firmar, y ZIP con notificaciones)
- Almacena las facturas en formato organizado para que el ERP las lea
- Registra un log de todas las operaciones
- Evita descargas duplicadas

## Requisitos

- Delphi 10.2 Tokyo o superior (o cualquier versión que soporte System.JSON y System.NetEncoding)
- Componentes Indy (incluidos en Delphi)
- Conexión a Internet
- Credenciales de acceso a Aruba Fatturazione Elettronica

## Instalación

1. Compilar el proyecto `ArubaDownloaderMain.pas`
2. Copiar `config.txt.example` a `config.txt`
3. Editar `config.txt` con tus credenciales de Aruba

## Configuración

Editar el archivo `config.txt`:

```
Username=tu_usuario_aruba
Password=tu_contraseña_aruba
DownloadPath=C:\Ruta\Donde\Guardar\Facturas
IsProduction=true
```

### Parámetros

- **Username**: Tu usuario de Aruba
- **Password**: Tu contraseña de Aruba
- **DownloadPath**: Ruta donde se guardarán las facturas. Si está vacío, se usa `Invoices` en el directorio del programa.
- **IsProduction**: `true` para ambiente de producción, `false` para demo

## Estructura de Archivos Descargados

Las facturas se guardan en la siguiente estructura:

```
Invoices/
  ├── [ID_Factura_1]/
  │   ├── [filename].xml.p7m          (factura firmada)
  │   ├── [filename].xml              (factura sin firmar)
  │   └── [filename].zip              (ZIP con factura y notificaciones)
  ├── [ID_Factura_2]/
  │   └── ...
  └── ...
```

## Ejecución Automática

Para ejecutar el programa diariamente, puedes usar el Programador de Tareas de Windows:

1. Abrir el Programador de Tareas de Windows
2. Crear una tarea básica
3. Configurar para ejecutarse diariamente
4. Especificar la ruta al ejecutable compilado
5. Configurar para ejecutarse aunque el usuario no haya iniciado sesión (si es necesario)

### Ejemplo de línea de comandos para Programador de Tareas:

```
"C:\Ruta\Al\Programa\ArubaDownloaderMain.exe"
```

## Logs

El programa genera un archivo de log `ArubaDownloader.log` en el mismo directorio del ejecutable con información sobre:
- Fechas y horas de ejecución
- Autenticación
- Búsqueda de facturas
- Descarga de archivos
- Errores encontrados

## Control de Facturas Descargadas

El programa mantiene un archivo `DownloadedInvoices.txt` que contiene la lista de IDs de facturas ya descargadas. Esto evita descargas duplicadas.

## Limitaciones de la API

- La API permite buscar facturas con un máximo de 2 días de diferencia entre fechas
- El programa busca facturas de los últimos 2 días en cada ejecución
- El token de autenticación expira en 30 minutos (el programa lo renueva automáticamente)

## Solución de Problemas

### Error de autenticación
- Verificar que las credenciales en `config.txt` sean correctas
- Verificar que la conexión a Internet funcione
- Si estás en demo, asegúrate de que `IsProduction=false`

### No se descargan facturas
- Verificar el log para ver si hay facturas disponibles
- Verificar que las fechas de búsqueda sean correctas
- Verificar que haya espacio en disco en la ruta de descarga

### Error de conexión SSL
- Asegurarse de tener los certificados SSL actualizados
- Verificar que no haya firewall bloqueando la conexión

## Notas Técnicas

- El programa utiliza la API v2 de Aruba Fatturazione Elettronica
- Las facturas se descargan en formato Base64 y se decodifican automáticamente
- El programa descarga tanto el archivo firmado (.p7m) como el sin firmar (.xml)
- El ZIP incluye la factura y todas las notificaciones asociadas

## Licencia

Este programa es proporcionado "tal cual" sin garantías.



