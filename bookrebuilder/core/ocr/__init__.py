"""Registro de motores OCR disponibles."""

from __future__ import annotations

from .base import OcrEngine, engine_available

__all__ = ["OcrEngine", "engine_available", "get_engine"]


def get_engine(name: str = "auto", **kwargs) -> OcrEngine:
    """Devuelve un motor OCR por nombre.

    ``auto`` elige Tesseract si está instalado y, si no, RapidOCR.
    """
    from .rapidocr_engine import RapidOcrEngine
    from .tesseract_engine import TesseractEngine

    if name == "auto":
        name = "tesseract" if engine_available("tesseract") else "rapidocr"
    if name == "tesseract":
        return TesseractEngine(**kwargs)
    if name == "rapidocr":
        return RapidOcrEngine(**kwargs)
    raise ValueError(f"Motor OCR desconocido: {name!r} (disponibles: auto, tesseract, rapidocr)")
