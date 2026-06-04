from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from LCI.pfi import get_photoplace

router = APIRouter()

DATA_DIR    = Path(__file__).parent / "data"
IMAGES_DIR  = DATA_DIR / "images"
LABELS_DIR  = DATA_DIR / "labels"
NOTES_FILE  = DATA_DIR / "notes.json"
GPS_LOG     = DATA_DIR / "gps_log.txt"

# ── Helpers ───────────────────────────────────────────────────────────────────

def _load_categories() -> Dict[int, str]:
    with open(NOTES_FILE, encoding="utf-8") as f:
        notes = json.load(f)
    return {c["id"]: c["name"] for c in notes["categories"]}


def _load_detections(image_stem: str, categories: Dict[int, str]) -> List[Dict]:
    """
    Lee el .txt YOLO de una imagen y devuelve una lista de detecciones
    con la misma estructura que PredictionResult.to_dict().
    
    Formato YOLO normalizado: class_id cx cy w h
    Las bbox se convierten a píxeles absolutos si la imagen existe,
    sino se devuelven normalizadas como [cx, cy, w, h].
    """
    label_path = LABELS_DIR / f"{image_stem}.txt"
    if not label_path.exists():
        return []

    img_w, img_h = _get_image_size(image_stem)

    detections = []
    for line in label_path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) != 5:
            continue
        cid = int(parts[0])
        cx, cy, w, h = map(float, parts[1:])

        if img_w and img_h:
            x1 = (cx - w / 2) * img_w
            y1 = (cy - h / 2) * img_h
            x2 = (cx + w / 2) * img_w
            y2 = (cy + h / 2) * img_h
            bbox = [x1, y1, x2, y2]
        else:
            bbox = [cx, cy, w, h]

        detections.append({
            "category": categories.get(cid, f"clase_{cid}"),
            "score":    1.0,
            "bbox":     bbox,
        })

    return detections


def _get_image_size(image_stem: str):
    """Devuelve (width, height) de la imagen o (None, None) si no existe."""
    for ext in (".JPG", ".jpg", ".jpeg", ".png", ".PNG"):
        path = IMAGES_DIR / f"{image_stem}{ext}"
        if path.exists():
            try:
                from PIL import Image
                with Image.open(path) as img:
                    return img.size
            except Exception:
                return None, None
    return None, None


def _get_gps(image_path: Path, gps_log_path: Path) -> Dict | None:
    """Llama a get_photoplace y devuelve un dict con las coordenadas o None."""
    try:
        gps_row = get_photoplace(str(image_path), str(gps_log_path))
        if gps_row.empty:
            return None
        row = gps_row.iloc[0]
        return {
            "latitude":  float(row["latitude"]),
            "longitude": float(row["longitude"]),
            "altitude":  float(row["altitude(m)"]) if "altitude(m)" in row else None,
            "accuracy":  float(row["accuracy(m)"]) if "accuracy(m)" in row else None,
            "timestamp": str(row["date time"]),
        }
    except Exception:
        return None


def _summarize(detections: List[Dict]) -> Dict[str, int]:
    summary: Dict[str, int] = {}
    for d in detections:
        summary[d["category"]] = summary.get(d["category"], 0) + 1
    return summary


def _build_feature(
    image_path: Path,
    detections: List[Dict],
    gps: Dict | None,
) -> Dict[str, Any]:
    geometry = (
        {"type": "Point", "coordinates": [gps["longitude"], gps["latitude"]]}
        if gps is not None
        else None
    )
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {
            "image_name":       image_path.name,
            "total_detections": len(detections),
            "model_name":       "ground_truth",
            "detections":       detections,
            "summary":          _summarize(detections),
            "gps":              gps,
            "gps_matched":      gps is not None,
        },
    }


# ── Endpoint dummy ────────────────────────────────────────────────────────────

@router.get("/dummy", response_class=JSONResponse)
def dummy():
    """
    Endpoint de prueba: lee las imágenes de data/images/, cruza sus timestamps
    EXIF con el log GPS y carga los labels manuales de data/labels/.
    Devuelve un GeoJSON FeatureCollection con la misma estructura que /analizar.
    """
    if not GPS_LOG.exists():
        raise HTTPException(
            status_code=500,
            detail=f"No se encontró el log GPS en {GPS_LOG}. "
                   f"Copiá tu .txt a data/gps_log.txt",
        )

    categories = _load_categories()

    image_paths = sorted(
        p for p in IMAGES_DIR.iterdir()
        if p.suffix.lower() in {".jpg", ".jpeg", ".png"}
    )

    if not image_paths:
        raise HTTPException(
            status_code=404,
            detail=f"No se encontraron imágenes en {IMAGES_DIR}",
        )

    features = []
    for img_path in image_paths:
        detections = _load_detections(img_path.stem, categories)
        gps        = _get_gps(img_path, GPS_LOG)
        features.append(_build_feature(img_path, detections, gps))

    geojson = {"type": "FeatureCollection", "features": features}
    return JSONResponse(content=geojson)