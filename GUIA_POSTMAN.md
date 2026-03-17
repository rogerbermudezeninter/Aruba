# Guía para Probar la API de Aruba con Postman

Esta guía te ayudará a verificar la autenticación y las peticiones a la API de Aruba usando Postman.

## Paso 1: Autenticación

### Configuración de la Petición

**Método:** `POST`

**URL:**
- **Producción:** `https://auth.fatturazioneelettronica.aruba.it/auth/signin`
- **Demo:** `https://demoauth.fatturazioneelettronica.aruba.it/auth/signin` ⬅️ **USA ESTA SI TIENES CREDENCIALES DEMO**

### Headers

En la pestaña **Headers**, agrega:
```
Content-Type: application/x-www-form-urlencoded
```

### Body

En la pestaña **Body**, selecciona **x-www-form-urlencoded** y agrega:

| Key | Value |
|-----|-------|
| `grant_type` | `password` |
| `username` | ``PREMIUM800000003111 (tu usuario) |
| `password` | `Fatturaelet26!` (tu contraseña) |

### Ejemplo de Body (raw):
```
grant_type=password&username=PREMIUM800000003111&password=Fatturaelet26!
```

### Respuesta Esperada

Si es exitosa, recibirás un JSON con:
```json
{
  "access_token": "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "Bearer",
  "expires_in": 1800
}
```

**Copia el `access_token`** para usarlo en las siguientes peticiones.

---

## Paso 2: Buscar Facturas Recibidas

### Configuración de la Petición

**Método:** `GET`

**URL:**
- **Producción:** `https://ws.fatturazioneelettronica.aruba.it/api/v2/invoices-in`
- **Demo:** `https://demows.fatturazioneelettronica.aruba.it/api/v2/invoices-in` ⬅️ **USA ESTA SI TIENES CREDENCIALES DEMO**

### Headers

En la pestaña **Headers**, agrega:
```
Authorization: Bearer {TU_ACCESS_TOKEN}
Accept: application/json
```

Reemplaza `{TU_ACCESS_TOKEN}` con el token que obtuviste en el Paso 1.

### Parámetros (Query Params)

En la pestaña **Params**, agrega:

| Key | Value | Descripción |
|-----|-------|-------------|
| `creationStartDate` | `2025-12-28T00:00:00Z` | Fecha inicio (ISO 8601) |
| `creationEndDate` | `2025-12-30T23:59:59Z` | Fecha fin (ISO 8601) |
| `page` | `1` | Número de página |
| `size` | `10` | Tamaño de página |
| `receiverCountry` | `IT` | **Obligatorio para Premium** |
| `receiverVatcode` | `01880020126` | **Obligatorio para Premium** |

### URL Completa de Ejemplo:
```
https://ws.fatturazioneelettronica.aruba.it/api/v2/invoices-in?creationStartDate=2025-12-28T00:00:00Z&creationEndDate=2025-12-30T23:59:59Z&page=1&size=10&receiverCountry=IT&receiverVatcode=01880020126
```

### Respuesta Esperada

Si es exitosa, recibirás un JSON con:
```json
{
  "content": [
    {
      "id": "123456",
      "filename": "IT01234567890_00123.xml.p7m",
      "creationDate": "2025-12-29T10:30:00Z",
      ...
    }
  ],
  "totalElements": 5,
  "totalPages": 1,
  "number": 0,
  "size": 10
}
```

---

## Paso 3: Obtener Detalle de una Factura

### Configuración de la Petición

**Método:** `GET`

**URL:**
- **Producción:** `https://ws.fatturazioneelettronica.aruba.it/api/v2/invoices-in/detail`
- **Demo:** `https://demows.fatturazioneelettronica.aruba.it/api/v2/invoices-in/detail` ⬅️ **USA ESTA SI TIENES CREDENCIALES DEMO**

### Headers

```
Authorization: Bearer {TU_ACCESS_TOKEN}
Accept: application/json
```

### Parámetros (Query Params)

| Key | Value |
|-----|-------|
| `id` | `123456` (ID de la factura del Paso 2) |
| `includeFile` | `true` |
| `includeUnsignedFile` | `true` |

### URL Completa de Ejemplo:
```
https://ws.fatturazioneelettronica.aruba.it/api/v2/invoices-in/detail?id=123456&includeFile=true&includeUnsignedFile=true
```

---

## Errores Comunes y Soluciones

### Error 400: "invalid_grant"
**Causa:** Usuario o contraseña incorrectos
**Solución:** Verifica las credenciales en el Paso 1

### Error 400: "Parametro obbligatorio. (Parameter 'receiverCountry')"
**Causa:** Falta el parámetro obligatorio para cuentas Premium
**Solución:** Agrega `receiverCountry` y `receiverVatcode` en los Query Params

### Error 401: "Unauthorized"
**Causa:** Token expirado o inválido
**Solución:** Obtén un nuevo token en el Paso 1

### Error 403: "Forbidden"
**Causa:** El token no tiene permisos para la operación
**Solución:** Verifica que estés usando el ambiente correcto (producción/demo)

---

## Colección de Postman

Puedes crear una colección en Postman con estas 3 peticiones:

1. **Autenticación** - POST a `/auth/signin`
2. **Buscar Facturas** - GET a `/api/v2/invoices-in`
3. **Detalle Factura** - GET a `/api/v2/invoices-in/detail`

### Variables de Entorno en Postman

Crea un entorno con estas variables:

| Variable | Valor Inicial |
|----------|---------------|
| `base_auth_url` | `https://auth.fatturazioneelettronica.aruba.it` |
| `base_api_url` | `https://ws.fatturazioneelettronica.aruba.it` |
| `username` | `PREMIUM800000003111` |
| `password` | `Fatturaelet26!` |
| `receiver_country` | `IT` |
| `receiver_vatcode` | `01880020126` |
| `access_token` | (se llena automáticamente después de autenticar) |

Luego puedes usar `{{access_token}}` en los headers y `{{base_api_url}}` en las URLs.

---

## Script de Postman para Auto-autenticación

En la pestaña **Tests** de la petición de autenticación, puedes agregar:

```javascript
if (pm.response.code === 200) {
    var jsonData = pm.response.json();
    pm.environment.set("access_token", jsonData.access_token);
    pm.environment.set("refresh_token", jsonData.refresh_token);
    console.log("Token guardado automáticamente");
}
```

Esto guardará automáticamente el token en las variables de entorno.

---

## Verificación Rápida

1. **Autenticación:** Debe retornar 200 con `access_token`
2. **Buscar Facturas:** Debe retornar 200 con un array `content` (puede estar vacío si no hay facturas)
3. **Si hay error 400 con "receiverCountry":** Tu cuenta es Premium y necesitas esos parámetros

