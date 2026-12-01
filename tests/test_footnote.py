"""Tests del re-OCR de la región de nota al pie (paso 5, D5) con motor stub."""

from __future__ import annotations

import numpy as np

from bookrebuilder.core.model import Block, Line, OcrPage, PageLayout, RawWord
from bookrebuilder.core.pipeline import _refine_footnote_region


class _StubEngine:
    def __init__(self, words):
        self._words = words

    def run(self, image, language, psm=None):
        return OcrPage(words=list(self._words), img_w=image.shape[1], img_h=image.shape[0], engine="stub")


def _layout_with_footnote(words_conf):
    lines = []
    for text, x0, y0, conf in words_conf:
        w = RawWord(text=text, x0=x0, y0=y0, x1=x0 + 40, y1=y0 + 18, conf=conf)
        lines.append(Line(words=[w], bbox=(x0, y0, x0 + 40, y0 + 18), kind="footnote", needs_refine=True))
    return PageLayout(blocks=[Block(lines=lines, bbox=(100, 660, 240, 708))], img_w=600, img_h=800, body_font_px=28.0)


def test_region_replaced_and_sorted_by_y_when_better():
    gray = np.zeros((800, 600), np.uint8)
    layout = _layout_with_footnote([("mala", 100, 660, 20.0), ("peor", 200, 690, 15.0)])
    better = [
        RawWord(text="linea", x0=300, y0=2070, x1=360, y1=2088, conf=90.0),
        RawWord(text="buena", x0=370, y0=2070, x1=430, y1=2088, conf=88.0),
        RawWord(text="otra", x0=300, y0=1980, x1=350, y1=1998, conf=92.0),
        RawWord(text="bien", x0=360, y0=1980, x1=410, y1=1998, conf=90.0),
    ]
    res = _refine_footnote_region(_StubEngine(better), gray, layout, "spa", 40.0)
    assert res is None
    fn_lines = [ln for b in layout.blocks for ln in b.lines if ln.kind == "footnote"]
    assert [ln.text for ln in fn_lines] == ["otra bien", "linea buena"], "orden por y dentro de la región"
    assert all(ln.needs_refine is False for ln in fn_lines)


def test_region_fallback_image_when_ocr_fails_and_old_low_conf():
    gray = np.zeros((800, 600), np.uint8)
    layout = _layout_with_footnote([("mala", 100, 660, 20.0), ("peor", 200, 690, 15.0)])
    res = _refine_footnote_region(_StubEngine([]), gray, layout, "spa", 40.0)
    assert res is not None, "nota con confianza baja y re-OCR nulo -> región a imagen"
    assert res == (100.0, 660.0, 240.0, 708.0)


def test_region_keeps_old_when_reocr_worse_and_old_ok():
    gray = np.zeros((800, 600), np.uint8)
    layout = _layout_with_footnote([("buena", 100, 660, 90.0), ("bien", 200, 690, 88.0)])
    worse = [RawWord(text="mal", x0=300, y0=1980, x1=340, y1=1998, conf=10.0)]
    res = _refine_footnote_region(_StubEngine(worse), gray, layout, "spa", 40.0)
    assert res is None, "si el re-OCR empeora y la nota era buena, se conserva lo anterior"
    fn_lines = [ln for b in layout.blocks for ln in b.lines if ln.kind == "footnote"]
    assert [ln.text for ln in fn_lines] == ["buena", "bien"]


def test_fallback_covers_page_guard():
    from bookrebuilder.core.model import Block, Line, PageLayout
    from bookrebuilder.core.pipeline import _fallback_covers_page

    def line(y):
        return Line(words=[RawWord(text="x", x0=0, y0=y, x1=50, y1=y + 20, conf=90)], bbox=(0, y, 100, y + 20))

    lines = [line(100 + i * 40) for i in range(10)]
    layout = PageLayout(blocks=[Block(lines=lines, bbox=(0, 100, 100, 500))], img_w=600, img_h=800)
    assert _fallback_covers_page(layout, []) is False
    assert _fallback_covers_page(layout, [(0, 100, 100, 140)]) is False
    big = [(0, 90, 100, 490)]
    assert _fallback_covers_page(layout, big) is True
