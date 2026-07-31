"""
inference/runner.py
───────────────────
Orquestador de inferencia ML + resolución GPS/EXIF.

Expone:
    run_campaign(img_paths, gps_log_path) → list[dict]
    get_track_point(img_path, gps_log_path) → dict | None
"""
from __future__ import annotations

import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Optional

from PIL import Image
from django.conf import settings

from .service import ModelService

# ── Configuración ──────────────────────────────────────────────────────────────
_BASE_DIR = Path(settings.BASE_DIR)
if str(_BASE_DIR) not in sys.path:
    sys.path.insert(0, str(_BASE_DIR))

_model_service: Optional[ModelService] = None
_executor = ThreadPoolExecutor(max_workers=4)


def _get_model_service() -> ModelService:
    """Instancia ModelService la primera vez que se llama (lazy init)."""
    global _model_service
    if _model_service is None:
        _model_service = ModelService(
            default_model_path=str(_BASE_DIR / 'modelos' / 'best.pt'),
            model_type='yolov8',
            default_device='cpu',
            default_confidence=0.3,
        )
    return _model_service


# ── GPS / EXIF ─────────────────────────────────────────────────────────────────

def get_track_point(img_path: str, gps_log_path: Optional[str]) -> Optional[dict]:
    """
    Resuelve las coordenadas GPS de una imagen:
      1. Si se adjuntó GPS log → usa LCI.pfi.get_photoplace()
      2. Si no hay log         → intenta leer EXIF de la imagen
    Devuelve un dict {latitude, longitude, altitude, accuracy, timestamp} o None.
    """
    if gps_log_path:
        try:
            from LCI.pfi import get_photoplace
            gps_row = get_photoplace(img_path, gps_log_path)
            if not gps_row.empty:
                row = gps_row.iloc[0]
                return {
                    'latitude':  float(row['latitude']),
                    'longitude': float(row['longitude']),
                    'altitude':  float(row['altitude(m)']) if 'altitude(m)' in row else None,
                    'accuracy':  float(row['accuracy(m)']) if 'accuracy(m)' in row else None,
                    'timestamp': str(row['date time']),
                    'gps_matched': True,
                }
        except Exception:
            pass  # LCI no disponible o sin match → continúa con EXIF

    # Fallback: EXIF
    try:
        from PIL.ExifTags import TAGS, GPSTAGS
        with Image.open(img_path) as im:
            exif_data = im._getexif() or {}
            for tag_id, value in exif_data.items():
                if TAGS.get(tag_id) == 'GPSInfo':
                    gps = {GPSTAGS.get(k, k): v for k, v in value.items()}

                    def _to_deg(vals):
                        d, m, s = vals
                        return float(d) + float(m) / 60 + float(s) / 3600

                    lat = _to_deg(gps.get('GPSLatitude', (0, 0, 0)))
                    lon = _to_deg(gps.get('GPSLongitude', (0, 0, 0)))
                    if gps.get('GPSLatitudeRef') == 'S':
                        lat = -lat
                    if gps.get('GPSLongitudeRef') == 'W':
                        lon = -lon
                    if lat != 0 or lon != 0:
                        return {
                            'latitude': lat, 'longitude': lon,
                            'altitude': None, 'accuracy': None, 'timestamp': None,
                            'gps_matched': False,
                        }
    except Exception:
        pass

    return None


# ── Inferencia ─────────────────────────────────────────────────────────────────

def _run_image(img_path: str, gps_log_path: Optional[str]) -> dict:
    """Ejecuta inferencia + GPS para una imagen. Devuelve dict con resultado."""
    track_point = get_track_point(img_path, gps_log_path)
    prediction = _get_model_service().run(
        image_path=img_path,
        slice_height=640,
        slice_width=640,
        overlap_height=0.1,
        overlap_width=0.1,
    )
    return {
        'image_name':       Path(img_path).name,
        'track_point':      track_point,
        'detections':       prediction.detections,
        'model_name':       prediction.model_name,
        'total_detections': prediction.total,
    }


def run_campaign(img_paths: list[str], gps_log_path: Optional[str]) -> list[dict]:
    """
    Orquesta la inferencia en paralelo para múltiples imágenes.

    Args:
        img_paths:    Lista de rutas absolutas a las imágenes temporales.
        gps_log_path: Ruta al archivo GPS log, o None.

    Returns:
        Lista de dicts con los resultados por imagen:
        [
            {
                'image_name': str,
                'track_point': dict | None,
                'detections': list[Detection],
                'model_name': str,
                'total_detections': int,
            },
            ...
        ]
    """
    futures = [
        _executor.submit(_run_image, path, gps_log_path)
        for path in img_paths
    ]
    return [f.result() for f in futures]
