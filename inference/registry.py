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

from .ultralytics_sahi import UltralyticsAdapter

MODEL_REGISTRY: dict[str, type[BaseModelAdapter]] = {
    "ultralytics":  UltralyticsAdapter,  # universal — detecta la arquitectura sola (YOLOv8/v10/v11/v26, etc.)
}