from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, List


# ══════════════════════════════════════════════════════════════════════════════
# Estructuras de datos del contrato
# Independientes del modelo concreto utilizado.
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class Detection:
    """Una detección individual devuelta por cualquier adaptador."""
    class_id: int
    category: str
    score: float
    bbox: List[float]   # [x1, y1, x2, y2]

    def to_dict(self) -> dict:
        return {
            "class_id": self.class_id,
            "category": self.category,
            "score": round(float(self.score), 3),
            "bbox": [float(v) for v in self.bbox],
        }


@dataclass
class PredictionResult:
    """
    Resultado estándar de inferencia.
    Independiente del modelo concreto utilizado.
    """

    detections: List[Detection]
    model_source: str           # "default" | "local"
    model_name: str             # nombre del archivo .pt
    raw: Any = field(default=None, repr=False)  # objeto SAHI crudo (para export_visuals)

    @property
    def total(self) -> int:
        return len(self.detections)

    def to_dict(self) -> dict:
        return {
            "total_detections": self.total,
            "model_source": self.model_source,
            "model_name": self.model_name,
            "detections": [d.to_dict() for d in self.detections],
        }