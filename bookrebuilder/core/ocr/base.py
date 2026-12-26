"""Interfaz común de motores OCR.

Cada motor devuelve un :class:`OcrPage` normalizado (palabras con caja en
píxeles y confianza), de modo que el resto del pipeline es independiente del
motor concreto (Tesseract, PaddleOCR/RapidOCR, docTR...).
"""

from __future__ import annotations

from typing import Protocol

import numpy as np

from ..model import OcrPage


class OcrEngine(Protocol):
    """Protocolo que cumple cualquier motor OCR de BookRebuilder."""

    name: str

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        """Reconoce ``image_bgr`` (imagen BGR) y devuelve las palabras.

        ``psm`` permite cambiar el modo de segmentación de página para recortes
        (p. ej. 7 = una sola línea, 8 = una sola palabra).
        """


def engine_available(name: str) -> bool:
    """Indica si el motor pedido está disponible en este sistema."""
    import importlib.util
    import shutil

    if name == "tesseract":
        return shutil.which("tesseract") is not None
    if name == "ocrmypdf":
        return shutil.which("ocrmypdf") is not None
    if name == "rapidocr":
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None
    if name == "paddle":
        from .paddle_engine import PaddleOcrEngine

        return PaddleOcrEngine.available()
    return False
