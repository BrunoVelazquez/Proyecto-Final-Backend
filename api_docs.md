# API Documentation

Base URL: `/api/`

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

Crea una campaña, procesa las imágenes con el modelo de Machine Learning, busca
geolocalización (via GPS log o EXIF) y devuelve los resultados consolidados en GeoJSON.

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
  - **Code:** 201 Created
  - **Content:**
    ```json
    {
      "campaign": {
        "id": 3,
        "title": "Nueva Campaña",
        "status": "completed",
        "image_count": 2
      },
      "geojson": {
        "type": "FeatureCollection",
        "features": [
          {
            "type": "Feature",
            "geometry": { "type": "Point", "coordinates": [-64.29, -42.21] },
            "properties": {
              "image_name": "foto1.jpg",
              "total_detections": 5,
              "model_name": "best.pt",
              "detections": ["..."],
              "summary": {"lobo": 5},
              "gps": {"...": "..."},
              "gps_matched": true
            }
          }
        ]
      }
    }
    ```
- **Error Responses:**
  - **Code:** 400 Bad Request — no se enviaron imágenes
  - **Code:** 500 Internal Server Error — fallo durante la inferencia ML

---

## 2. Base de Datos & GeoJSON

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

## 3. Imágenes

### Obtener Imagen

Devuelve el binario (JPEG) de la imagen. Soporta resolución original o miniatura en tiempo real. Busca primero en disco local, y si no la encuentra, intenta descargarla desde Supabase Storage.

- **URL:** `/db/imagenes/:filename/`
- **Method:** `GET`
- **Query Params:**
  - `res`: `orig` (default) o `thumb`
- **Success Response:**
  - **Code:** 200 OK
  - **Content-Type:** `image/jpeg`

### Obtener URLs de Imagen

Devuelve las rutas absolutas donde se puede acceder a la imagen y su thumbnail (resolución miniatura).

- **URL:** `/db/imagenes/:filename/urls/`
- **Method:** `GET`
- **Success Response:**
  - **Code:** 200 OK
  - **Content:**
    ```json
    {
      "image_name": "DSC_0001.JPG",
      "original_url": "http://localhost:8000/api/db/imagenes/DSC_0001.JPG/?res=orig",
      "thumbnail_url": "http://localhost:8000/api/db/imagenes/DSC_0001.JPG/?res=thumb",
      "cloud_url": null
    }
    ```

---

## 4. Integración Externa

### Overpass Proxy

Proxy del lado del servidor para consultar la API de Overpass (OpenStreetMap) evadiendo problemas de CORS y bloqueos de seguridad del navegador.

- **URL:** `/overpass/`
- **Method:** `GET` o `POST`
- **Data Params / Query Params:**
  - `data`: Query válida de Overpass QL (Required). Ej: `[out:json];node(42.2,-64.3,42.3,-64.2);out 5;`
- **Success Response:**
  - **Code:** 200 OK
  - **Content:** Resultado original enviado por el servidor de Overpass (usualmente JSON estructurado).
