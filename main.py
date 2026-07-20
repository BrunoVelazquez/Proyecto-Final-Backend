from __future__ import annotations

import asyncio
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, List

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

from custom_router import router as custom_router
from geojson_builder import build_geojson
from inference import ModelService
from LCI.pfi import get_photoplace
from jwt_fastapi import TokenUser, get_current_user
from email_service import send_analysis_complete_email

app = FastAPI()
app.include_router(custom_router)

# ── Configuración del modelo ────────────────────────────────────────────────

DEFAULT_MODEL_PATH = str(Path(__file__).parent / "modelos" / "best.pt")

SLICE_HEIGHT   = 640
SLICE_WIDTH    = 640
OVERLAP_HEIGHT = 0.1
OVERLAP_WIDTH  = 0.1

model_service = ModelService(
    default_model_path=DEFAULT_MODEL_PATH,
    model_type="yolov8",
    default_device="cpu",
    default_confidence=0.3,
)

_executor = ThreadPoolExecutor(max_workers=4)


# ── Helpers ──────────────────────────────────────────────────────────────────

def _procesar_imagen(img_path: str, gps_log_path: str) -> dict:
    gps_row = get_photoplace(img_path, gps_log_path)

    if not gps_row.empty:
        row = gps_row.iloc[0]
        track_point = {
            "latitude":  float(row["latitude"]),
            "longitude": float(row["longitude"]),
            "altitude":  float(row["altitude(m)"]) if "altitude(m)" in row else None,
            "accuracy":  float(row["accuracy(m)"]) if "accuracy(m)" in row else None,
            "timestamp": str(row["date time"]),
        }
    else:
        track_point = None

    prediction = model_service.run(
        image_path=img_path,
        slice_height=SLICE_HEIGHT,
        slice_width=SLICE_WIDTH,
        overlap_height=OVERLAP_HEIGHT,
        overlap_width=OVERLAP_WIDTH,
    )

    return {
        "image_name":       Path(img_path).name,
        "track_point":      track_point,
        "detections":       prediction.detections,
        "model_name":       prediction.model_name,
        "total_detections": prediction.total,
    }


# ── Diagnóstico ───────────────────────────────────────────────────────────────

@app.post("/test")
async def test(request: Request):
    form = await request.form()
    return {
        "keys": list(form.keys()),
        "content_type": request.headers.get("content-type", "")[:80],
    }


# ── Endpoint principal ────────────────────────────────────────────────────────

@app.post("/analizar", response_class=JSONResponse)
async def analizar(
    imagenes: Annotated[List[UploadFile], File()],
    gps_log:  Annotated[UploadFile, File()],
    current_user: Annotated[TokenUser, Depends(get_current_user)],
):
    loop = asyncio.get_event_loop()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        gps_path = tmpdir / gps_log.filename
        gps_path.write_bytes(await gps_log.read())

        async def guardar(upload: UploadFile) -> Path:
            path = tmpdir / upload.filename
            path.write_bytes(await upload.read())
            return path

        img_paths = await asyncio.gather(*[guardar(u) for u in imagenes])

        tareas = [
            loop.run_in_executor(
                _executor, _procesar_imagen, str(p), str(gps_path)
            )
            for p in img_paths
        ]

        try:
            results = await asyncio.gather(*tareas)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))

    # Modelo utilizado
    model_name = results[0].get("model_name", "YOLOv8") if results else "YOLOv8"

    # Enviar correo en segundo plano con el detalle completo de resultados
    asyncio.create_task(
        send_analysis_complete_email(
            recipient_email=current_user.email,
            recipient_name=current_user.name,
            results=list(results),
            model_name=model_name,
        )
    )

    geojson = build_geojson(list(results))
    return JSONResponse(content=geojson)


@app.get("/")
def root():
    return {"message": "API de detección con geolocalización activa."}


@app.post("/test-email")
async def test_email(
    current_user: Annotated[TokenUser, Depends(get_current_user)],
):
    """
    Endpoint de prueba para verificar la configuración SMTP.
    Envía un correo de ejemplo al usuario autenticado y espera el resultado.
    """
    try:
        await send_analysis_complete_email(
            recipient_email=current_user.email,
            recipient_name=current_user.name,
            image_count=12,
            total_detections=47,
            detections_by_class={"plástico": 28, "madera": 11, "metal": 8},
            model_name="YOLOv8-Test",
        )
        return {
            "ok": True,
            "message": f"Correo de prueba enviado exitosamente a {current_user.email}.",
        }
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Error al enviar correo: {exc}")


import json
@app.get("/dummy")
def dummy():
    ruta_archivo = "./geojson_example.json"

    with open(ruta_archivo, "r", encoding="utf-8") as archivo:
        contenido = json.load(archivo)
        
    return contenido