from __future__ import annotations

from .base import BaseModelAdapter

# ══════════════════════════════════════════════════════════════════════════════
# Registro central de adaptadores
#
# Para agregar un nuevo tipo de modelo:
#   1. Crear adapters/<nombre>.py con una clase que herede BaseModelAdapter.
#   2. Importarla aquí y registrarla con su clave string.
#   3. Instanciar ModelService con model_type="<clave>".
#
# El registro está separado de base.py para evitar imports circulares
# y mantener la responsabilidad de "qué existe" en un único lugar.
# ══════════════════════════════════════════════════════════════════════════════

from .yolov8_sahi import YOLOv8SAHIAdapter

MODEL_REGISTRY: dict[str, type[BaseModelAdapter]] = {
    "yolov8": YOLOv8SAHIAdapter,
    # "yolov9": YOLOv9SAHIAdapter,
    # "rtdetr":  RTDETRAdapter,
}