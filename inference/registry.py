from __future__ import annotations

from .base import BaseModelAdapter

# ══════════════════════════════════════════════════════════════════════════════
# Registro central de adaptadores
#
# Para agregar un nuevo tipo de modelo:
#   1. Crear inference/<nombre>.py con una clase que herede BaseModelAdapter.
#   2. Importarla aquí y registrarla con su clave string.
#   3. Instanciar ModelService con model_type="<clave>".
# ══════════════════════════════════════════════════════════════════════════════

from .yolov8_sahi      import YOLOv8SAHIAdapter
from .ultralytics_sahi import UltralyticsAdapter

MODEL_REGISTRY: dict[str, type[BaseModelAdapter]] = {
    "yolov8":       YOLOv8SAHIAdapter,   # adaptador original, tipo específico
    "ultralytics":  UltralyticsAdapter,  # universal — detecta la versión sola
}