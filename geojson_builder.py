from __future__ import annotations

from typing import Any, Dict, List, Optional

from inference.models import Detection

def build_geojson(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Construye un GeoJSON FeatureCollection para OpenStreetMap/Leaflet.

    Cada result debe tener:
        {
            "image_name":       str,
            "track_point":      dict | None,  # viene de get_photoplace()
            "detections":       list[Detection],
            "model_name":       str,
            "total_detections": int,
        }
    """
    features = []

    for r in results:
        tp: Optional[Dict] = r["track_point"]

        geometry = (
            {"type": "Point", "coordinates": [tp["longitude"], tp["latitude"]]}
            if tp is not None
            else None
        )

        properties = {
            "image_name":       r["image_name"],
            "total_detections": r["total_detections"],
            "model_name":       r["model_name"],
            "detections":       [d.to_dict() for d in r["detections"]],
            "summary":          _summarize(r["detections"]),
            "gps":              tp,
            "gps_matched":      tp is not None,
        }

        features.append({
            "type":       "Feature",
            "geometry":   geometry,
            "properties": properties,
        })

    return {"type": "FeatureCollection", "features": features}


def _summarize(detections: List[Detection]) -> Dict[str, int]:
    summary: Dict[str, int] = {}
    for d in detections:
        summary[d.category] = summary.get(d.category, 0) + 1
    return summary