"""Tests de detección de figuras: rechazo de texto disfrazado, manchas sólidas y bordes."""

from __future__ import annotations

import cv2
import numpy as np

from bookrebuilder.core.figures import _looks_like_text, detect_figures
from bookrebuilder.core.model import OcrPage, RawWord


def _ocr_with_words(words):
    return OcrPage(words=words, img_w=1000, img_h=1400)


def test_rejects_solid_black_blob():
    binary = np.zeros((1400, 1000), np.uint8)
    cv2.rectangle(binary, (400, 600), (600, 800), 255, -1)
    ocr = _ocr_with_words([])
    figs = detect_figures(binary, ocr, min_area_frac=0.005)
    assert figs == []


def test_rejects_border_shadow():
    binary = np.zeros((1400, 1000), np.uint8)
    binary[:, :30] = 255
    ocr = _ocr_with_words([])
    figs = detect_figures(binary, ocr, min_area_frac=0.005)
    assert figs == []


def test_rejects_textlike_region():
    binary = np.zeros((1400, 1000), np.uint8)
    for y in range(500, 700, 25):
        cv2.putText(binary, "texto de prueba", (400, y), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    ocr = _ocr_with_words([])
    figs = detect_figures(binary, ocr, min_area_frac=0.005)
    assert figs == []


def test_keeps_real_drawing():
    binary = np.zeros((1400, 1000), np.uint8)
    cv2.circle(binary, (500, 700), 120, 255, 6)
    cv2.line(binary, (350, 700), (650, 700), 255, 4)
    ocr = _ocr_with_words([])
    figs = detect_figures(binary, ocr, min_area_frac=0.005)
    assert len(figs) == 1
    assert not figs[0].dubious


def test_ocr_words_are_masked():
    binary = np.zeros((1400, 1000), np.uint8)
    cv2.putText(binary, "hola mundo", (100, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.0, 255, 3)
    word = RawWord(text="hola mundo", x0=95, y0=165, x1=265, y1=215, conf=90)
    ocr = _ocr_with_words([word])
    figs = detect_figures(binary, ocr, min_area_frac=0.001)
    assert figs == []


def test_looks_like_text_bands():
    roi = np.zeros((200, 300), np.uint8)
    for y in range(20, 180, 30):
        roi[y : y + 8, 20:280] = 255
    assert _looks_like_text(roi)
    solid = np.zeros((200, 300), np.uint8)
    cv2.circle(solid, (150, 100), 80, 255, -1)
    assert not _looks_like_text(solid)


def test_no_fake_rules_on_text_only_page():
    import tempfile
    from pathlib import Path

    import pymupdf
    from conftest import make_text_pdf, scanify

    from bookrebuilder.core.config import JobConfig
    from bookrebuilder.core.pipeline import run_job

    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        pages = [
            [(f"Linea de texto numero {i} sin ningun filete ni barra", 72, 100 + i * 24, 11, False)] for i in range(15)
        ]
        make_text_pdf(td / "t.pdf", pages)
        scanify(td / "t.pdf", td / "s.pdf")
        cfg = JobConfig(input_path=td / "s.pdf", output_path=td / "o.pdf", engine="auto", overwrite=True)
        rep = run_job(cfg)
        assert rep.pages_rebuilt == 1
        with pymupdf.open(td / "o.pdf") as dst:
            assert len(dst[0].get_drawings()) == 0, "filetes falsos pintados en página de solo texto (R10)"


def test_real_rule_detected():
    import cv2
    import numpy as np

    from bookrebuilder.core.layout import detect_rules

    binary = np.zeros((1400, 1000), np.uint8)
    cv2.rectangle(binary, (100, 700), (700, 704), 255, -1)
    cv2.putText(binary, "texto normal arriba", (100, 650), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    rules = detect_rules(binary, 1000, 1400, [])
    assert len(rules) == 1
    assert rules[0].kind == "rule"
