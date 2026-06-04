from __future__ import annotations

import hashlib
from abc import abstractmethod
from pathlib import Path

from .interface import ModelAdapterProtocol
from .models import PredictionResult


# ══════════════════════════════════════════════════════════════════════════════
# Implementación base — BaseModelAdapter
#
# Implementa ModelAdapterProtocol y añade:
#   • Atributos estándar (model_path, confidence, device).
#   • Caché interna del modelo cargado (_model).
#   • Hash de configuración para detectar cambios y reusar instancias.
#   • Helpers: is_loaded, ensure_loaded, invalidate_cache.
#
# Los adaptadores concretos (YOLOv8SAHIAdapter, etc.) heredan de esta clase
# y sólo necesitan implementar load() y predict().
# ══════════════════════════════════════════════════════════════════════════════

class BaseModelAdapter(ModelAdapterProtocol):
    """
    Clase base para adaptadores de modelos de detección.

    Provee gestión de ciclo de vida (carga, caché, invalidación) y
    un hash de configuración que ModelService usa para reusar adaptadores
    sin recargar el modelo cuando los parámetros no cambian.
    """

    def __init__(self, model_path: str, confidence: float, device: str) -> None:
        self.model_path: str   = model_path
        self.confidence: float = confidence
        self.device: str       = device

        self._model = None                          # instancia interna del modelo
        self._config_hash: str = self._hash_config()

    # ── Contrato obligatorio (deben implementar las subclases) ────────────

    @abstractmethod
    def load(self) -> None:
        """
        Carga el modelo en memoria.
        La implementación debe asignar el objeto cargado a `self._model`.
        """

    @abstractmethod
    def predict(
        self,
        image_path: str,
        slice_height: int = 512,
        slice_width: int = 512,
        overlap_height: float = 0.2,
        overlap_width: float = 0.2,
    ) -> PredictionResult:
        """Ejecuta inferencia y devuelve un PredictionResult."""

    # ── Helpers de ciclo de vida (disponibles para subclases) ─────────────

    @property
    def is_loaded(self) -> bool:
        """True si el modelo ya está en memoria."""
        return self._model is not None

    def ensure_loaded(self) -> None:
        """Llama a load() sólo si el modelo no está en memoria todavía."""
        if not self.is_loaded:
            self.load()

    def invalidate_cache(self) -> None:
        """Descarga el modelo de memoria; fuerza recarga en la próxima predicción."""
        self._model = None

    # ── Internos ──────────────────────────────────────────────────────────

    def _hash_config(self) -> str:
        """Hash MD5 de la configuración actual para detectar cambios de parámetros."""
        key = f"{self.model_path}|{self.confidence}|{self.device}"
        return hashlib.md5(key.encode()).hexdigest()

    def __repr__(self) -> str:
        status = "cargado" if self.is_loaded else "no cargado"
        return (
            f"{self.__class__.__name__}("
            f"model='{Path(self.model_path).name}', "
            f"device='{self.device}', "
            f"conf={self.confidence}, "
            f"status={status})"
        )