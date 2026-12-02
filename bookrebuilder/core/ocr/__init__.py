"""Registro de motores OCR disponibles."""

from __future__ import annotations

from .base import OcrEngine, engine_available

__all__ = ["OcrEngine", "engine_available", "get_engine"]


def get_engine(name: str = "auto", **kwargs) -> OcrEngine:
    """Devuelve un motor OCR por nombre.

    ``auto`` elige Tesseract si está instalado y, si no, RapidOCR.
    ``ocrmypdf`` usa el binario ocrmypdf (con su preprocesado) y extrae la capa
    resultante con coordenadas.
    """
    from .ocrmypdf_engine import OcrMyPdfEngine
    from .rapidocr_engine import RapidOcrEngine
    from .tesseract_engine import TesseractEngine

    if name == "auto":
        name = "tesseract" if engine_available("tesseract") else "rapidocr"
    if name == "tesseract":
        if not engine_available("tesseract"):
            raise ValueError("tesseract no está instalado (instálalo o usa --engine rapidocr/ocrmypdf)")
        return TesseractEngine(**kwargs)
    if name == "rapidocr":
        return RapidOcrEngine(**kwargs)
    if name == "ocrmypdf":
        if not engine_available("ocrmypdf"):
            raise ValueError("ocrmypdf no está instalado (pip install ocrmypdf, con tesseract y ghostscript)")
        return OcrMyPdfEngine(**kwargs)
    raise ValueError(f"Motor OCR desconocido: {name!r} (disponibles: auto, tesseract, rapidocr, ocrmypdf)")
