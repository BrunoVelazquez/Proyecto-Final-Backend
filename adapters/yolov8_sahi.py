from __future__ import annotations

from pathlib import Path

from .base import BaseModelAdapter
from .models import Detection, PredictionResult


# ══════════════════════════════════════════════════════════════════════════════
# Adaptador concreto — YOLOv8SAHIAdapter
#
# Usa SAHI + Ultralytics YOLOv8 para inferencia con sliced prediction.
# Hereda toda la gestión de ciclo de vida de BaseModelAdapter y sólo
# implementa load() y predict().
#
# Dependencias:
#   pip install sahi ultralytics
# ══════════════════════════════════════════════════════════════════════════════

class YOLOv8SAHIAdapter(BaseModelAdapter):
    """
    Adaptador para modelos YOLOv8 ejecutados con SAHI (sliced prediction).

    Implementa `load()` mediante AutoDetectionModel de SAHI y
    `predict()` mediante get_sliced_prediction().
    """

    _SAHI_MODEL_TYPE = "yolov8"

    # ── Contrato: load ────────────────────────────────────────────────────

    def load(self) -> None:
        """Inicializa AutoDetectionModel de SAHI con el .pt indicado."""
        try:
            from sahi import AutoDetectionModel
        except ImportError as exc:
            raise ImportError(
                "SAHI no está instalado. Ejecutá: pip install sahi ultralytics"
            ) from exc

        print(f"[YOLOv8SAHIAdapter] Cargando modelo: {self.model_path} en {self.device}")
        self._model = AutoDetectionModel.from_pretrained(
            model_type=self._SAHI_MODEL_TYPE,
            model_path=self.model_path,
            confidence_threshold=self.confidence,
            device=self.device,
        )
        print("[YOLOv8SAHIAdapter] Modelo listo.")

    # ── Contrato: predict ─────────────────────────────────────────────────

    def predict(
        self,
        image_path: str,
        slice_height: int = 512,
        slice_width: int = 512,
        overlap_height: float = 0.2,
        overlap_width: float = 0.2,
    ) -> PredictionResult:
        """
        Corre get_sliced_prediction() de SAHI y empaqueta el resultado
        en un PredictionResult estándar.

        El campo `model_source` queda vacío; ModelService lo completa.
        """
        self.ensure_loaded()

        try:
            from sahi.predict import get_sliced_prediction
        except ImportError as exc:
            raise ImportError(
                "SAHI no está instalado. Ejecutá: pip install sahi ultralytics"
            ) from exc

        print(f"[YOLOv8SAHIAdapter] Procesando: {Path(image_path).name}")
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
                category=pred.category.name,
                score=pred.score.value,
                bbox=pred.bbox.to_xyxy(),
            )
            for pred in raw.object_prediction_list
        ]

        return PredictionResult(
            detections=detections,
            model_source="",        # ModelService lo completa
            model_name=Path(self.model_path).name,
            raw=raw,
        )