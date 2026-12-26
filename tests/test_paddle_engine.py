"""Motor OCR opcional PaddleOCR (PP-OCRv5/v6): interfaz común y registro."""

from __future__ import annotations

import importlib.util

import numpy as np
import pytest

from bookrebuilder.core.model import OcrPage

pytest.importorskip("cv2")
from bookrebuilder.core.ocr import engine_available, get_engine  # noqa: E402

if importlib.util.find_spec("paddleocr") is None or importlib.util.find_spec("paddle") is None:
    pytest.skip("paddleocr/paddlepaddle no están instalados", allow_module_level=True)


def _page_image() -> np.ndarray:
    import cv2

    img = np.full((400, 900, 3), 250, np.uint8)
    for k, text in enumerate(["Texto del cuerpo del libro", "segunda linea de prueba"]):
        cv2.putText(img, text, (40, 120 + k * 120), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 20, 3)
    return img


def test_paddle_engine_available_and_registered():
    assert engine_available("paddle")
    eng = get_engine("paddle")
    assert eng.name == "paddle"


def test_paddle_engine_produces_normalized_ocr_page():
    eng = get_engine("paddle")
    ocr = eng.run(_page_image(), "spa")
    assert isinstance(ocr, OcrPage)
    assert ocr.engine == "paddle"
    assert ocr.img_w == 900 and ocr.img_h == 400
    texts = " ".join(w.text for w in ocr.words).lower()
    assert "texto" in texts and "linea" in texts, ocr.words
    assert all(0.0 <= w.conf <= 100.0 for w in ocr.words)
    for w in ocr.words:
        assert w.x0 <= w.x1 and w.y0 <= w.y1
