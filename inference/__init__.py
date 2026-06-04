"""
Paquete de adaptadores de modelos de detección.

Exports públicos
────────────────
ModelService          → único punto de entrada desde Flask
ModelAdapterProtocol  → interfaz a tipar en anotaciones externas
BaseModelAdapter      → clase base para implementar nuevos adaptadores
Detection             → dataclass de una detección individual
PredictionResult      → dataclass del resultado de inferencia completo
MODEL_REGISTRY        → dict con los adaptadores disponibles
"""

from .interface import ModelAdapterProtocol
from .base      import BaseModelAdapter
from .models    import Detection, PredictionResult
from .registry  import MODEL_REGISTRY
from .service   import ModelService

__all__ = [
    "ModelAdapterProtocol",
    "BaseModelAdapter",
    "Detection",
    "PredictionResult",
    "MODEL_REGISTRY",
    "ModelService",
]