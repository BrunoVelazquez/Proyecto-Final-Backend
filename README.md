# Lobiti — Backend

> Sistema backend del proyecto de monitoreo aéreo, detección automática y curación interactiva de fauna costera mediante modelos de Deep Learning.

## Tabla de contenidos

1. [Stack tecnológico](#1-stack-tecnológico)
2. [Requisitos previos](#2-requisitos-previos)
3. [Instalación y puesta en marcha](#3-instalación-y-puesta-en-marcha)
4. [Variables de entorno](#4-variables-de-entorno)
5. [Estructura del proyecto](#5-estructura-del-proyecto)
6. [Arquitectura](#6-arquitectura)
7. [Autenticación y permisos](#7-autenticación-y-permisos)
8. [Pipeline de inferencia](#8-pipeline-de-inferencia)
9. [Georreferenciación y exportación GeoJSON](#9-georreferenciación-y-exportación-geojson)
10. [Concurrencia y tareas en segundo plano](#10-concurrencia-y-tareas-en-segundo-plano)
11. [Integraciones externas](#11-integraciones-externas)
12. [Base de datos](#12-base-de-datos)
13. [API](#13-api)
14. [Docker y despliegue](#14-docker-y-despliegue)

---

## 1. Stack tecnológico

| Área                          | Tecnologías                                                                                      |
| ----------------------------- | ------------------------------------------------------------------------------------------------ |
| Lenguaje y framework          | Python 3, Django 6, Django REST Framework, `django-cors-headers`                                 |
| Autenticación                 | JWT (`djangorestframework-simplejwt`) + `CustomJWTAuthentication` (`users/authentication.py`)    |
| Permisos                      | `IsAuthenticated`, `CanEditDetections`, `IsIPForImage`                                           |
| Base de datos                 | SQLite (`db.sqlite3`) por defecto; listo para PostgreSQL (`psycopg2-binary`, `dj-database-url`)  |
| Visión por computadora        | PyTorch, Ultralytics 8.4.x (**YOLOv10x** por defecto en `modelos/best.pt`), SAHI 0.14.x          |
| Imágenes y georreferenciación | Pillow, LCI (`ImageLabUNS/LCI`), `exifread`, `pandas`, `geopandas`, GeoJSON                      |
| Concurrencia                  | `threading.Thread`, `concurrent.futures.ThreadPoolExecutor(max_workers=4)`                       |
| Integraciones                 | Supabase Storage (fallback de imágenes), Overpass API / OpenStreetMap, SMTP (`django.core.mail`) |
| Configuración y despliegue    | `python-dotenv`, Docker                                                                          |

## 2. Requisitos previos

- Python 3.11+ y `pip`
- Git
- Docker (opcional, para ejecución en contenedor)
- Credenciales SMTP (para notificaciones por correo al finalizar cada campaña)
- GPU con CUDA (opcional; acelera la inferencia, sin ella corre en CPU)
- Archivo de pesos del modelo por defecto en `modelos/best.pt`

## 3. Instalación y puesta en marcha

```bash
git clone https://github.com/BrunoVelazquez/Proyecto-Final-Backend
cd Proyecto-Final-Backend

python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.bat

pip install -r requirements.txt

cp .env.example .env             # completar los valores (ver sección 4)

python manage.py migrate
python manage.py createsuperuser # opcional (para Django Admin)
python manage.py runserver
```

Verificación: abrir `http://localhost:8000/api/hello` (debe responder `{"message": "Hello world!"}`) o `http://localhost:8000/admin/`.

> **Nota:** la primera inferencia puede tardar más porque se carga el modelo `modelos/best.pt` en memoria.

## 4. Variables de entorno

Se leen desde `.env` mediante `python-dotenv` en `backend/settings.py`. **Nunca** commitear el `.env` real.

| Variable              | Obligatoria | Descripción                                                        | Ejemplo / Default   |
| --------------------- | ----------- | ------------------------------------------------------------------ | ------------------- |
| `SECRET_KEY`          | Sí          | Clave secreta de Django                                            | `cambiar-esto`      |
| `EMAIL_HOST`          | Sí (emails) | Servidor SMTP                                                      | `smtp.gmail.com`    |
| `EMAIL_PORT`          | No          | Puerto SMTP                                                        | `587`               |
| `EMAIL_USE_TLS`       | No          | Usar TLS en SMTP (`True` / `False`)                                | `True`              |
| `EMAIL_HOST_USER`     | Sí (emails) | Usuario / remitente SMTP                                           | `usuario@gmail.com` |
| `EMAIL_HOST_PROVIDER` | Sí (emails) | Contraseña / App Password SMTP (`EMAIL_HOST_PASSWORD` en settings) | `<secreto>`         |
| `MAX_MODEL_UPLOAD_MB` | No          | Límite máximo en MB para archivos `.pt` personalizados             | `200`               |

## 5. Estructura del proyecto

```text
Proyecto-Final-Backend/
├── manage.py
├── backend/                     # settings.py, urls.py, wsgi.py, asgi.py
├── users/                       # modelo User, login JWT (CustomJWTAuthentication) y permisos
├── campaigns/                   # campañas, imágenes, detecciones, GeoJSON, soft delete, SMTP y proxy Overpass
├── inference/                   # ModelService, MODEL_REGISTRY, BaseModelAdapter, UltralyticsAdapter y runner.py
├── modelos/                     # pesos del modelo por defecto (best.pt — YOLOv10x)
├── data/                        # imágenes persistidas (data/images/) y datos GPS/referencia
├── db.sqlite3                   # base de datos local SQLite
├── Dockerfile
├── requirements.txt
└── .env.example
```

## 6. Arquitectura

```text
Cliente Web (Vue 3 + Leaflet)
      │  HTTPS + JWT
      ▼
Django + DRF (/api/)
      │
      ├──► Ingesta síncrona (persiste en data/images/ + 202 Accepted)
      │        └──► Hilo en segundo plano → ThreadPoolExecutor (4 workers)
      │                 ├──► LCI + EXIF (georreferenciación GPS)
      │                 └──► UltralyticsAdapter + SAHI (inferencia particionada)
      │
      ├──► Supabase Storage (respaldo de imágenes si no están en disco local)
      ├──► Overpass API (proxy server-side con fallback, ajuste a línea de costa)
      └──► SMTP (notificación de finalización con resumen por clase)
      │
      ▼
SQLite (transaction.atomic)
```

Decisiones de diseño relevantes:

- La ingesta persiste las imágenes en `data/images/`, responde `202 Accepted` y delega el procesamiento a un hilo en segundo plano para no bloquear al cliente.
- La inferencia se paraleliza por imagen con un pool acotado a 4 workers para controlar el uso de memoria y CPU.
- Las escrituras críticas (persistencia de campaña y reemplazo masivo de detecciones) se ejecutan dentro de `transaction.atomic()`.

## 7. Autenticación y permisos

- Autenticación por **JWT** con `CustomJWTAuthentication` en `users/authentication.py`.
- Flujo: `POST /api/login/` → `token` JWT → cabecera `Authorization: Bearer <token>`.
- Todas las rutas requieren autenticación por defecto, excepto `/api/login/`, `/api/hello` y `/api/images/<filename>/`.

| Permiso             | Qué controla                                                                                    |
| ------------------- | ----------------------------------------------------------------------------------------------- |
| `IsAuthenticated`   | Requiere token JWT válido                                                                       |
| `CanEditDetections` | Verifica que el usuario autenticado sea el dueño de la campaña activa asociada a la imagen      |
| `IsIPForImage`      | Verifica que el usuario autenticado sea el dueño de la campaña activa al modificar su ubicación |

## 8. Pipeline de inferencia

- **Modelo por defecto:** **YOLOv10x** en `modelos/best.pt` (7 clases: `ave`, `destetado`, `hembra`, `lactante`, `macho`, `lobo`, `negativo`), umbral de confianza `0.3`.
- **Desacoplamiento:** patrón Adaptador (`ModelAdapterProtocol` → `BaseModelAdapter` → `UltralyticsAdapter`) combinado con `MODEL_REGISTRY` y `ModelService`.
- **Modelos propios (`.pt`):** se puede adjuntar opcionalmente un archivo `.pt` de Ultralytics en el campo `modelo` de `POST /api/campaigns/` (validado en extensión, tamaño `≤ 200 MB` y firma ZIP de PyTorch). Se ejecuta en un `ModelService` dedicado que se libera con `release()` y se borra del directorio temporal al finalizar.
- **SAHI (_sliced inference_):**
  - Tamaño de slice: `640×640` px
  - Solapamiento: `10%` horizontal y vertical (`0.1`)
  - Fusión de predicciones: `GREEDYNMM` (métrica `IOS`, umbral `0.5`)

## 9. Georreferenciación y exportación GeoJSON

- **Prioridad 1 — Log GPS de vuelo:** si se adjunta `gps_log`, se empareja cada imagen con la traza mediante `LCI.pfi.get_photoplace` (`ImageLabUNS/LCI`, `exifread`, `pandas`, `geopandas`), obteniendo latitud, longitud, altitud, precisión y marca temporal (`gps_matched = True`).
- **Prioridad 2 — Respaldo EXIF:** si no hay log o no hay coincidencia, se lee el bloque `GPSInfo` de los metadatos EXIF con Pillow (`gps_matched = False`).
- **Exportación GeoJSON:** `GET /api/campaigns/<id>/` devuelve un `FeatureCollection` listo para Leaflet/OpenStreetMap con geometrías de punto, URLs de imagen original/miniatura, resumen por clase y detecciones.
- **Ajuste a línea de costa:** asistido mediante el proxy a Overpass API (`/api/overpass/`).

## 10. Concurrencia y tareas en segundo plano

- `threading.Thread`: desacopla la ingesta de la petición HTTP (`POST /api/campaigns/`).
- `ThreadPoolExecutor(max_workers=4)`: procesa las imágenes de una campaña en paralelo.
- Consideraciones:
  - Los hilos viven en el proceso del servidor; si el proceso se reinicia, las tareas en curso se interrumpen.
  - Para entornos productivos con alto volumen se proyecta migrar a colas de tareas asíncronas (Celery + Redis) y subida directa a Object Storage (ver [ARQUITECTURA_SUBIDA_ESCALABLE.md](ARQUITECTURA_SUBIDA_ESCALABLE.md)).

## 11. Integraciones externas

| Servicio           | Uso                                         | Notas                                                                                                 |
| ------------------ | ------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| Overpass API / OSM | Ajuste a línea de costa (proxy server-side) | Fallback automático entre `overpass-api.de`, `overpass.kumi.systems` y `maps.mail.ru` (timeout `40s`) |
| SMTP               | Correo al finalizar el procesamiento        | Usa `django.core.mail` (`MailSender.send_campaign_completed_email`)                                   |

## 12. Base de datos

- Desarrollo: SQLite (`db.sqlite3`).
- Producción recomendada: PostgreSQL vía `dj-database-url`.
- **Modelos principales:** `User`, `Campaign` (con _soft delete_ vía `deleted_at` y `ActiveCampaignManager`), `CampaignImage` (con `detections_summary` preagregado en JSON) y `Detection` (`bbox` en píxeles absolutos).

```bash
python manage.py makemigrations
python manage.py migrate
python manage.py test campaigns.tests_custom_model campaigns.tests_delete_campaign
```

## 13. API

Referencia detallada en [api_docs.md](api_docs.md).

| Método        | Ruta                           | Descripción                                                | Auth                |
| ------------- | ------------------------------ | ---------------------------------------------------------- | ------------------- |
| `POST`        | `/api/login/`                  | Iniciar sesión y obtener token JWT                         | No                  |
| `GET`         | `/api/hello`                   | Healthcheck simple                                         | No                  |
| `GET`         | `/api/campaigns/`              | Listar campañas activas del usuario                        | `IsAuthenticated`   |
| `POST`        | `/api/campaigns/`              | Crear campaña + inferencia en segundo plano (`202`)        | `IsAuthenticated`   |
| `GET`         | `/api/campaigns/<id>/`         | Obtener detalle de campaña en formato GeoJSON              | `IsAuthenticated`   |
| `DELETE`      | `/api/campaigns/<id>/`         | Soft delete de campaña (`completed` o `error`)             | `IsAuthenticated`   |
| `GET`         | `/api/images/<filename>/`      | Servir imagen original (`?res=orig`) o miniatura (`thumb`) | No                  |
| `PUT`         | `/api/images/<id>/detections/` | Reemplazo masivo atómico de detecciones                    | `CanEditDetections` |
| `PUT`         | `/api/images/<id>/location/`   | Actualizar coordenadas GPS de una imagen                   | `IsIPForImage`      |
| `GET`, `POST` | `/api/overpass/`               | Proxy server-side hacia Overpass API (OSM)                 | `IsAuthenticated`   |

## 14. Docker y despliegue

```bash
docker build -t lobiti-backend .
docker run --env-file .env -p 8000:8000 lobiti-backend
```
