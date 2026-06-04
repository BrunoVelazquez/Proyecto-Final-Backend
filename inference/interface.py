from __future__ import annotations

from typing import Protocol, runtime_checkable

from .models import PredictionResult


# ══════════════════════════════════════════════════════════════════════════════
# Interfaz pura — ModelAdapterProtocol
#
# Define el contrato que cualquier adaptador de modelo DEBE satisfacer.
# Al usar Protocol no se hereda estado ni comportamiento: es una interfaz
# estructural pura. Un adaptador es compatible si implementa estos métodos
# con las firmas correctas, independientemente de su jerarquía de clases.
#
# Reglas del contrato:
#   • load()    — inicializa el modelo y lo deja listo para inferencia.
#   • predict() — recibe una imagen y parámetros de slicing; devuelve
#                 siempre un PredictionResult.
#   • El adaptador NO decide si el modelo es "default" o "local";
#     esa responsabilidad pertenece a ModelService.
# ══════════════════════════════════════════════════════════════════════════════

@runtime_checkable
class ModelAdapterProtocol(Protocol):
    """
    Interfaz estructural para adaptadores de modelos de detección.

    Cualquier clase que implemente `load()` y `predict()` con estas
    firmas satisface el protocolo, sin necesidad de heredar de él.
    """

    def load(self) -> None:
        """
        Carga el modelo en memoria y lo deja listo para inferencia.
        Se puede llamar varias veces (idempotente si ya está cargado).
        """
        ...

    def predict(
        self,
        image_path: str,
        slice_height: int = 512,
        slice_width: int = 512,
        overlap_height: float = 0.2,
        overlap_width: float = 0.2,
    ) -> PredictionResult:
        """
        Ejecuta inferencia sobre la imagen en `image_path`.

        Args:
            image_path:      Ruta absoluta a la imagen.
            slice_height:    Alto de cada tile (px) para sliced prediction.
            slice_width:     Ancho de cada tile (px) para sliced prediction.
            overlap_height:  Proporción de solapamiento vertical  (0.0–1.0).
            overlap_width:   Proporción de solapamiento horizontal (0.0–1.0).

        Returns:
            PredictionResult con las detecciones y metadata del modelo.
            El campo `model_source` lo completa ModelService.
        """
        ...