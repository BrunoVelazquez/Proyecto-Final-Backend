# API Documentation

Base URL: `/api/`

---

## 0. Autenticación y Login

Todos los endpoints (excepto el login y los endpoints públicos) requieren autenticación mediante un **Token JWT** firmado. El token debe enviarse en los headers HTTP de la siguiente manera:

`Authorization: Bearer <token>`

Si no se envía un token válido, la API devolverá un error `401 Unauthorized`.

### Iniciar Sesión

Recibe credenciales y devuelve el token JWT del usuario.

- **URL:** `/login/`
- **Method:** `POST`
- **Headers:** `Content-Type: application/json`
- **Body:**
  ```json
  {
      "mail": "brunovelazquez327@gmail.com",
      "password": "mypassword"
  }
  ```
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "token": "eyJhbGciOiJIUzI1NiIsInR5c...",
      "user": {
        "id": 1,
        "nombre": "Bruno Velazquez",
        "mail": "brunovelazquez327@gmail.com"
      }
    }
    ```
- **Error Responses:**
  - **Code:** 401 Unauthorized — credenciales inválidas.
  - **Code:** 400 Bad Request — faltan parámetros.

---

## 0. Hello World

- **URL:** `/hello`
- **Method:** `GET`
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "message": "Hello world!"
    }
    ```

---

## 1. Campañas

### Listar Campañas

Obtiene todas las campañas ordenadas por fecha descendente.

- **URL:** `/campaigns/`
- **Method:** `GET`
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "count": 1,
      "campaigns": [
        {
          "id": 1,
          "title": "Censo Aéreo 2023",
          "description": "Relevamiento de fauna...",
          "status": "completed",
          "date": "2023-10-04",
          "date_uploaded": "2026-01-01T00:00:00Z",
          "model_used": "best.pt",
          "image_count": 52
        }
      ]
    }
    ```

### Crear Campaña + Analizar Imágenes

Crea una campaña y delega el procesamiento de las imágenes con el modelo de Machine Learning a un proceso en segundo plano. La API responde inmediatamente indicando que la campaña está en estado `processing`. Al finalizar, se envía un correo electrónico al usuario y el estado cambia a `completed`.

- **URL:** `/campaigns/`
- **Method:** `POST`
- **Headers:** `Content-Type: multipart/form-data`
- **Data Params (Form Data):**
  - `imagenes`: Archivo(s) de imagen (Required, múltiple)
  - `title`: string (Optional, default: `"Nueva Campaña"`)
  - `description`: string (Optional)
  - `date`: string YYYY-MM-DD (Optional)
  - `model_used`: string (Optional, default: `"yolov8"`)
  - `gps_log`: Archivo TXT/CSV de trazas de vuelo (Optional)
- **Success Response:**
  - **Code:** 202 Accepted
  - **Content:**
    ```json
    {
      "campaign": {
        "id": 3,
        "title": "Nueva Campaña",
        "status": "processing",
        "image_count": 2
      },
      "message": "La campaña está siendo procesada en segundo plano."
    }
    ```
- **Error Responses:**
  - **Code:** 400 Bad Request — no se enviaron imágenes
  - **Code:** 500 Internal Server Error — fallo inesperado al iniciar el procesamiento

---

### Crear Campaña Mock (Pruebas)

Simula la subida y procesamiento de imágenes, forzando la creación de la campaña a nombre del usuario de prueba (`brunovelazquez327@gmail.com`) y llenando la base de datos con los resultados pre-procesados estáticos (`seed_user_3.json`). Todo esto ocurre en segundo plano sin ejecutar el modelo ML real.
Al finalizar, envía un correo de notificación.

- **URL:** `/campaigns/mock/`
- **Method:** `POST`
- **Data Params (Form Data):**
  - `title`: string (Optional, default: `"Campaña Mock (Desde JSON)"`)
  - `description`: string (Optional)
- **Success Response:**
  - **Code:** 202 Accepted
  - **Content:**
    ```json
    {
      "campaign": {
        "id": 4,
        "title": "Campaña Mock (Desde JSON)",
        "status": "processing"
      },
      "message": "Campaña mock iniciada. Recibirás el correo en breve."
    }
    ```

---

### Obtener Detalle de Campaña (GeoJSON)

Devuelve las detecciones de una campaña específica estructuradas como `FeatureCollection` de GeoJSON, compatible con Leaflet/OpenStreetMap.

- **URL:** `/campaigns/:id/`
- **Method:** `GET`
- **URL Params:**
  - `id` (integer, required): ID de la campaña.
- **Success Response:**
  - **Code:** 200 OK
  - **Content:** Un objeto GeoJSON completo (`type: "FeatureCollection"`) con las imágenes y detecciones de esa campaña.
- **Error Response:**
  - **Code:** 404 Not Found — si la campaña con ese `id` no existe.

---

## 2. Imágenes

### Obtener Imagen

Devuelve el binario (JPEG) de la imagen. Soporta resolución original o miniatura en tiempo real. Busca primero en disco local, y si no la encuentra, intenta descargarla desde Supabase Storage.

- **URL:** `/images/:filename/`
- **Method:** `GET`
- **Query Params:**
  - `res`: `orig` (default) o `thumb`
- **Success Response:**
  - **Code:** 200 OK
  - **Content-Type:** `image/jpeg`

### Guardar Detecciones (Bulk Replace)

Reemplaza masivamente todas las detecciones de una imagen con el estado final enviado por el frontend. Borra las detecciones anteriores y crea las nuevas de forma atómica. Recalcula `detections_summary` automáticamente.

- **URL:** `/images/:image_id/detections/`
- **Method:** `PUT`
- **URL Params:**
  - `image_id` (integer, required): ID interno de la imagen en la base de datos.
- **Headers:** `Content-Type: application/json`
- **Body:** Arreglo de detecciones con el estado final del editor.
  ```json
  [
    {"category": "Ballena", "score": 0.95, "bbox": [10, 20, 100, 200]},
    {"category": "Lobo marino", "score": 1.0, "bbox": [15, 30, 40, 50]}
  ]
  ```
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "image_id": 42,
      "image_name": "DSC_0001.JPG",
      "total_detections": 2,
      "summary": {"Ballena": 1, "Lobo marino": 1}
    }
    ```
- **Error Responses:**
  - **Code:** 404 Not Found — si no existe la imagen con ese ID.
  - **Code:** 400 Bad Request — si el body no es un arreglo JSON.


### Actualizar Ubicación (Manual o Ajuste a Costa)

Permite actualizar las coordenadas GPS de una imagen específica de forma individual. 
Utilizado cuando un usuario mueve un marcador manualmente en el mapa, o cuando se aplica el ajuste a la línea de costa.

- **URL:** `/images/:image_id/location/`
- **Method:** `PUT`
- **URL Params:**
  - `image_id` (integer, required): ID interno de la imagen en la base de datos.
- **Headers:** `Content-Type: application/json`
- **Body:**
  ```json
  {
    "latitude": -42.12345,
    "longitude": -64.98765
  }
  ```
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "image_id": 42,
      "image_name": "DSC_0001.JPG",
      "latitude": -42.12345,
      "longitude": -64.98765,
      "status": "ok"
    }
    ```
- **Error Responses:**
  - **Code:** 404 Not Found — si no existe la imagen.
  - **Code:** 400 Bad Request — si faltan parámetros en el body o son inválidos.


## 3. Integración Externa

### Overpass Proxy

Proxy del lado del servidor para consultar la API de Overpass (OpenStreetMap) evadiendo problemas de CORS y bloqueos de seguridad del navegador.

- **URL:** `/overpass/`
- **Method:** `GET` o `POST`
- **Data Params / Query Params:**
  - `data`: Query válida de Overpass QL (Required). Ej: `[out:json];node(42.2,-64.3,42.3,-64.2);out 5;`
- **Success Response:**
  - **Code:** 200 OK
  - **Content:** Resultado original enviado por el servidor de Overpass (usualmente JSON estructurado).

---

## 4. Grupos de Investigación

Todos los endpoints requieren `Authorization: Bearer <token>` salvo que se indique lo contrario.

**Roles:**
- **IP** (Investigador Principal): administra el GI, invita/quita miembros, gestiona campañas del GI.
- **IA** (Investigador Asistente): CRUD de detecciones en imágenes de campañas del GI. **No puede** modificar ubicaciones.

> Un mismo usuario puede ser IP en un GI e IA en otro (rol contextual).

---

### Listar Grupos del Usuario

- **URL:** `/grupos/`
- **Method:** `GET`
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "count": 1,
      "grupos": [
        {
          "id": 1,
          "nombre": "Grupo Ballenas 2024",
          "descripcion": "...",
          "created_at": "2026-08-24T18:00:00Z",
          "member_count": 3,
          "mi_rol": "IP"
        }
      ]
    }
    ```

---

### Crear Grupo

- **URL:** `/grupos/`
- **Method:** `POST`
- **Body:** `{ "nombre": "Grupo Ballenas 2024", "descripcion": "Opcional" }`
- **Success Response:**
  - **Code:** 201 Created — devuelve el detalle completo. El creador queda como **IP** automáticamente.

---

### Detalle del Grupo

- **URL:** `/grupos/:id/`
- **Method:** `GET`
- **Permiso:** Ser miembro del GI.
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "id": 1,
      "nombre": "Grupo Ballenas 2024",
      "descripcion": "...",
      "created_by": { "id": 1, "nombre": "Bruno", "mail": "b@mail.com" },
      "created_at": "...",
      "campaign_count": 5,
      "mi_rol": "IP",
      "membresias": [
        { "id": 1, "user": { "id": 1, "nombre": "Bruno", "mail": "..." }, "rol": "IP", "joined_at": "..." }
      ]
    }
    ```

---

### Editar Grupo

- **URL:** `/grupos/:id/`
- **Method:** `PUT`
- **Permiso:** IP del GI.
- **Body:** `{ "nombre": "Nuevo nombre", "descripcion": "..." }`
- **Success Response:** 200 OK — devuelve el detalle actualizado.

---

### Eliminar Grupo

- **URL:** `/grupos/:id/`
- **Method:** `DELETE`
- **Permiso:** IP del GI.
- **Behavior:** Las campañas del GI se desvinculan y pasan a ser campañas personales de sus respectivos creadores.
- **Success Response:** 200 OK — `{ "message": "Grupo eliminado correctamente." }`

---

### Listar Miembros del Grupo

- **URL:** `/grupos/:id/members/`
- **Method:** `GET`
- **Permiso:** Miembro del GI.
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "count": 2,
      "members": [
        { "id": 1, "user": { "id": 1, "nombre": "Bruno", "mail": "..." }, "rol": "IP", "joined_at": "..." },
        { "id": 2, "user": { "id": 2, "nombre": "Ana", "mail": "..." }, "rol": "IA", "joined_at": "..." }
      ]
    }
    ```

---

### Quitar Miembro del Grupo

- **URL:** `/grupos/:id/members/:user_id/`
- **Method:** `DELETE`
- **Permiso:** IP del GI.
- **Restricción:** No se puede quitar al último IP; debe eliminarse el grupo.
- **Success Response:** 200 OK — `{ "message": "Miembro eliminado del grupo." }`
- **Error Response:** 400 Bad Request — si es el último IP del grupo.

---

### Cambiar Rol de un Miembro

- **URL:** `/grupos/:id/members/:user_id/`
- **Method:** `PATCH`
- **Permiso:** IP del GI.
- **Body:** `{ "rol": "IA" }` *(valores válidos: `"IP"`, `"IA"`)*
- **Restricción:** No se puede degradar al último IP.
- **Success Response:** 200 OK — devuelve la membresía actualizada.

---

### Invitar Usuario al Grupo

El IP selecciona el rol que tendrá el invitado (`"IP"` o `"IA"`).

- **URL:** `/grupos/:id/invite/`
- **Method:** `POST`
- **Permiso:** IP del GI.
- **Body:**
  ```json
  { "mail": "investigador@universidad.edu", "rol": "IA" }
  ```
- **Behavior:**
  - Mail **ya registrado**: se agrega directamente → **201 Created**.
  - Mail **no registrado**: se genera token y se envía e-mail → **202 Accepted**.
- **Success Responses:**
  - **Code:** 201 Created — `{ "message": "investigador@... fue agregado/a al grupo como IA." }`
  - **Code:** 202 Accepted — `{ "message": "Invitación enviada a investigador@... como IA." }`
- **Error Response:** 400 Bad Request — si el mail ya es miembro.

---

### Aceptar Invitación (vía link de mail)

- **URL:** `/invitations/:token/accept/`
- **Method:** `POST`
- **Auth:** No requiere token JWT (endpoint público).
- **Body (solo si el usuario NO está registrado):**
  ```json
  { "nombre": "Nuevo Investigador", "password": "mipassword123" }
  ```
- **Behavior:**
  - Usuario ya tiene cuenta con ese mail: se lo agrega al GI (body vacío aceptado).
  - No tiene cuenta: se registra con nombre + password y se lo agrega al GI.
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "message": "Bienvenido/a al grupo Grupo Ballenas 2024.",
      "token": "eyJhbGci...",
      "user": { "id": 5, "nombre": "Nuevo Investigador", "mail": "..." }
    }
    ```
- **Error Responses:**
  - **Code:** 404 Not Found — token inválido.
  - **Code:** 410 Gone — invitación ya usada o expirada.
  - **Code:** 400 Bad Request — faltan nombre o password para el registro.

---

### Listar Campañas de un Grupo

- **URL:** `/campaigns/?grupo=:id`
- **Method:** `GET`
- **Permiso:** Ser miembro del GI.
- **Note:** Sin el parámetro `?grupo`, devuelve solo las campañas **personales** del usuario (sin GI asignado).
- **Success Response:** 200 OK — mismo formato que `/campaigns/` filtrado al GI indicado.
- **Error Response:** 403 Forbidden — si no sos miembro del grupo.
