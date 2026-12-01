"""Motor OCR opcional RapidOCR (modelos PaddleOCR en ONNX, todo local).

Útil como motor adicional cuando Tesseract no está disponible o para
documentos difíciles. Devuelve la misma salida normalizada :class:`OcrPage`;
al no tener identificadores de línea, el agrupado en líneas se hace
geométricamente en ``layout``.
"""

from __future__ import annotations

import importlib.util

import numpy as np

from ..model import OcrPage, RawWord


class RapidOcrEngine:
    """Envuelve ``rapidocr_onnxruntime.RapidOCR`` en la interfaz común."""

    name = "rapidocr"

    def __init__(self):
        if importlib.util.find_spec("rapidocr_onnxruntime") is None:
            raise RuntimeError("rapidocr-onnxruntime no está instalado (extra 'rapidocr')")
        from rapidocr_onnxruntime import RapidOCR

        self._ocr = RapidOCR()

    @staticmethod
    def available() -> bool:
        return importlib.util.find_spec("rapidocr_onnxruntime") is not None

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        h, w = image_bgr.shape[:2]
        result, _elapse = self._ocr(image_bgr)
        words: list[RawWord] = []
        if result:
            for quad, text, score in result:
                xs = [p[0] for p in quad]
                ys = [p[1] for p in quad]
                words.append(
                    RawWord(
                        text=str(text).strip(),
                        x0=int(min(xs)),
                        y0=int(min(ys)),
                        x1=int(max(xs)),
                        y1=int(max(ys)),
                        conf=float(score) * 100.0,
                    )
                )
        return OcrPage(words=[w for w in words if w.text], img_w=w, img_h=h, engine=self.name)
