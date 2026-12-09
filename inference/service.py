from __future__ import annotations

from pathlib import Path
import threading
from typing import Optional

from .base import BaseModelAdapter
from .interface import ModelAdapterProtocol
from .models import PredictionResult
from .registry import MODEL_REGISTRY


# ══════════════════════════════════════════════════════════════════════════════
# ModelService
#
# Capa de servicio que:
#   • Decide si usar el modelo default del servidor o uno local (subido
#     por el usuario).
#   • Instancia y reutiliza el adaptador correcto según MODEL_REGISTRY.
#   • Recarga el adaptador sólo cuando cambia la configuración (path /
#     confidence / device), comparando hashes.
# ══════════════════════════════════════════════════════════════════════════════

class ModelService:
    """
    Punto de entrada único para ejecutar inferencia sobre imágenes.

    Uso típico:
        service = ModelService(default_model_path="modelos/best.pt")
        result  = service.run(
            image_path="/tmp/uploads/foto.JPG",
            use_local=True,
            local_path="/tmp/uploads/modelo.pt",
            confidence=0.3,
            device="cpu",
        )
    """

    def __init__(
        self,
        default_model_path: str,
        model_type: str = "ultralytics",
        default_device: str = "cpu",
        default_confidence: float = 0.3,
    ) -> None:
        if model_type not in MODEL_REGISTRY:
            raise ValueError(
                f"Tipo de modelo '{model_type}' no registrado. "
                f"Opciones disponibles: {list(MODEL_REGISTRY.keys())}"
            )

        self._default_model_path  = default_model_path
        self._model_type          = model_type
        self._default_device      = default_device
        self._default_confidence  = default_confidence

        self._adapter: Optional[BaseModelAdapter] = None
        self._adapter_hash: Optional[str]         = None
        self._lock = threading.Lock()

    # ── API pública ────────────────────────────────────────────────────────

    def warmup(
        self,
        use_local: bool = False,
        local_path: Optional[str] = None,
        confidence: Optional[float] = None,
        device: Optional[str] = None,
    ) -> None:
        """Carga el adaptador por adelantado antes de paralelizar la inferencia."""
        resolved_path, _ = self._resolve_model_path(use_local, local_path)
        conf = confidence if confidence is not None else self._default_confidence
        dev  = device     if device     is not None else self._default_device
        self._get_adapter(resolved_path, conf, dev)

    def release(self) -> None:
        """Descarga el adaptador de memoria (útil para modelos temporales de un solo uso)."""
        with self._lock:
            if self._adapter is not None:
                self._adapter.invalidate_cache()
                self._adapter = None
                self._adapter_hash = None

    def run(
        self,
        image_path: str,
        use_local: bool = False,
        local_path: Optional[str] = None,
        confidence: Optional[float] = None,
        device: Optional[str] = None,
        slice_height: int = 512,
        slice_width: int = 512,
        overlap_height: float = 0.2,
        overlap_width: float = 0.2,
    ) -> PredictionResult:
        """
        Ejecuta inferencia sobre `image_path`.

        Args:
            image_path:     Ruta a la imagen a procesar.
            use_local:      True  → usa `local_path` (subido por el usuario).
                            False → usa el modelo default del servidor.
            local_path:     Ruta al .pt local. Requerido si use_local=True.
            confidence:     Umbral de confianza (sobreescribe el default).
            device:         Dispositivo de inferencia (sobreescribe el default).
            slice_*:        Parámetros de sliced prediction para SAHI.
        """
        resolved_path, source_label = self._resolve_model_path(use_local, local_path)

        conf = confidence if confidence is not None else self._default_confidence
        dev  = device     if device     is not None else self._default_device

        adapter = self._get_adapter(resolved_path, conf, dev)

        result = adapter.predict(
            image_path=image_path,
            slice_height=slice_height,
            slice_width=slice_width,
            overlap_height=overlap_height,
            overlap_width=overlap_width,
        )

        result.model_source = source_label
        return result

    # ── Internos ───────────────────────────────────────────────────────────

    def _resolve_model_path(
        self, use_local: bool, local_path: Optional[str]
    ) -> tuple[str, str]:
        """Devuelve (ruta_resuelta, etiqueta_de_fuente)."""
        if use_local:
            if not local_path or not Path(local_path).exists():
                raise FileNotFoundError(
                    "Se seleccionó modo local pero no se encontró el archivo .pt."
                )
            return local_path, "local"

        if not Path(self._default_model_path).exists():
            raise FileNotFoundError(
                f"Modelo default no encontrado: {self._default_model_path}"
            )
        return self._default_model_path, "default"

    def _get_adapter(
        self, model_path: str, confidence: float, device: str
    ) -> BaseModelAdapter:
        """
        Devuelve el adaptador activo (thread-safe).
        Lo recarga sólo si la configuración (path / confidence / device) cambió.
        """
        with self._lock:
            AdapterClass = MODEL_REGISTRY[self._model_type]
            candidate    = AdapterClass(model_path, confidence, device)

            if self._adapter is None or self._adapter_hash != candidate._config_hash:
                self._adapter      = candidate
                self._adapter_hash = candidate._config_hash
                self._adapter.load()

            return self._adapter