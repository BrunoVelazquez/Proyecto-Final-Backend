from __future__ import annotations

from pathlib import Path

from .base import BaseModelAdapter
from .models import Detection, PredictionResult


# ══════════════════════════════════════════════════════════════════════════════
# Adaptador universal Ultralytics + SAHI
#
# Ultralytics detecta automáticamente la arquitectura del .pt:
# YOLOv8, YOLOv9, YOLOv10, YOLOv11, RT-DETR, etc.
#
# No hace falta especificar el tipo de modelo — se infiere del archivo.
# ══════════════════════════════════════════════════════════════════════════════

class UltralyticsAdapter(BaseModelAdapter):
    """
    Adaptador universal para cualquier modelo soportado por Ultralytics.
    Carga el .pt con SAHI usando model_type='ultralytics', que delega
    la detección de arquitectura a Ultralytics internamente.
    """

    _SAHI_MODEL_TYPE = "ultralytics"

    def load(self) -> None:
        try:
            from sahi import AutoDetectionModel
        except ImportError as exc:
            raise ImportError(
                "SAHI no está instalado. Ejecutá: pip install sahi ultralytics"
            ) from exc

        print(f"[UltralyticsAdapter] Cargando modelo: {self.model_path} en {self.device}")
        self._model = AutoDetectionModel.from_pretrained(
            model_type=self._SAHI_MODEL_TYPE,
            model_path=self.model_path,
            confidence_threshold=self.confidence,
            device=self.device,
        )
        print(f"[UltralyticsAdapter] Modelo listo.")

    def predict(
        self,
        image_path: str,
        slice_height: int = 512,
        slice_width: int = 512,
        overlap_height: float = 0.2,
        overlap_width: float = 0.2,
    ) -> PredictionResult:
        self.ensure_loaded()

        try:
            from sahi.predict import get_sliced_prediction
        except ImportError as exc:
            raise ImportError("SAHI no está instalado.") from exc

        print(f"[UltralyticsAdapter] Procesando: {Path(image_path).name}")
        raw = get_sliced_prediction(
            image_path,
            self._model,
            slice_height=slice_height,
            slice_width=slice_width,
            overlap_height_ratio=overlap_height,
            overlap_width_ratio=overlap_width,
        )

        detections = [
            Detection(
                class_id=pred.category.id,
                category=pred.category.name,
                score=pred.score.value,
                bbox=pred.bbox.to_xyxy(),
            )
            for pred in raw.object_prediction_list
        ]

        return PredictionResult(
            detections=detections,
            model_source="",
            model_name=Path(self.model_path).name,
            raw=raw,
        )