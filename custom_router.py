from __future__ import annotations

import asyncio
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Annotated, List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from geojson_builder import build_geojson
from inference import ModelService
from LCI.pfi import get_photoplace
from jwt_fastapi import TokenUser, get_current_user
from email_service import send_analysis_complete_email

router = APIRouter(prefix="/custom", tags=["custom"])

_executor = ThreadPoolExecutor(max_workers=4)

SLICE_HEIGHT   = 640
SLICE_WIDTH    = 640
OVERLAP_HEIGHT = 0.1
OVERLAP_WIDTH  = 0.1


# ── Helpers ───────────────────────────────────────────────────────────────────

def _procesar_imagen(
    img_path: str,
    gps_log_path: str,
    model_service: ModelService,
) -> dict:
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


# ── Endpoint ──────────────────────────────────────────────────────────────────

@router.post("/analizar", response_class=JSONResponse)
async def analizar_custom(
    imagenes: Annotated[List[UploadFile], File(description="Imágenes JPG/PNG")],
    gps_log:  Annotated[UploadFile,       File(description="Log GPS .txt")],
    modelo:   Annotated[UploadFile,       File(description="Pesos del modelo .pt — cualquier versión de YOLO")],
    current_user: Annotated[TokenUser, Depends(get_current_user)],
):
    """
    Inferencia con modelo personalizado.

    Recibe un .pt de cualquier arquitectura soportada por Ultralytics
    (YOLOv8, YOLOv9, YOLOv10, YOLOv11, RT-DETR, etc.) y lo corre
    automáticamente sin necesidad de especificar el tipo.
    """
    if not modelo.filename.endswith(".pt"):
        raise HTTPException(status_code=422, detail="El modelo debe ser un archivo .pt")

    loop = asyncio.get_event_loop()

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)

        gps_path    = tmpdir / gps_log.filename
        modelo_path = tmpdir / modelo.filename

        gps_path.write_bytes(await gps_log.read())
        modelo_path.write_bytes(await modelo.read())

        async def guardar(upload: UploadFile) -> Path:
            path = tmpdir / upload.filename
            path.write_bytes(await upload.read())
            return path

        img_paths = await asyncio.gather(*[guardar(u) for u in imagenes])

        # ModelService con el adaptador universal — detecta la arquitectura sola
        custom_service = ModelService(
            default_model_path=str(modelo_path),
            model_type="ultralytics",
            default_device="cpu",
            default_confidence=0.3,
        )

        tareas = [
            loop.run_in_executor(
                _executor,
                _procesar_imagen,
                str(p),
                str(gps_path),
                custom_service,
            )
            for p in img_paths
        ]

        try:
            results = await asyncio.gather(*tareas)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))

    # Modelo utilizado
    model_name = Path(modelo.filename).stem or "Modelo personalizado"

    # Enviar correo en segundo plano con el detalle completo de resultados
    asyncio.create_task(
        send_analysis_complete_email(
            recipient_email=current_user.email,
            recipient_name=current_user.name,
            results=list(results),
            model_name=f"Custom: {model_name}",
        )
    )

    geojson = build_geojson(list(results))
    return JSONResponse(content=geojson)