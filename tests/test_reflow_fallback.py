"""Regresión del repliegue de bloque: si insert_textbox no cabe (retorno < 0,
la simulación de _wrap_height no coincide con el ajuste real), NO se pierde el
bloque entero: se reintenta con tamaño menor y, si aun así no cabe, se colocan
las líneas una a una."""

from __future__ import annotations

import numpy as np
import pymupdf

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.fonts import resolve_font_set
from bookrebuilder.core.model import Block, Line, OcrPage, PageLayout, RawWord
from bookrebuilder.core.rebuild import FontCache, rebuild_page
from bookrebuilder.core.renderer import PageImage

DPI = 300.0
S = 72.0 / DPI
IMG_W, IMG_H = 1200, 1600


def _img() -> PageImage:
    arr = np.full((IMG_H, IMG_W, 3), 255, np.uint8)
    return PageImage(img=arr, sx=S, sy=S, ox=0.0, oy=0.0, dpi=DPI, source="test")


def test_unfittable_reflow_falls_back_to_per_line_placement():
    cfg = JobConfig(input_path="in.pdf", output_path="out.pdf", engine="auto").resolved()
    doc = pymupdf.open()
    src_page = doc.new_page(width=IMG_W * S, height=IMG_H * S)
    out = pymupdf.open()

    words = []
    lines = []
    for i in range(6):
        y0 = 200 + i * 30
        ws = [
            RawWord(text="palabra", x0=100, y0=y0, x1=160, y1=y0 + 25, conf=95.0),
            RawWord(text="rota", x0=100 + 400, y0=y0, x1=460, y1=y0 + 25, conf=95.0),  # hueco > 4x altura
        ]
        words.extend(ws)
        lines.append(Line(words=ws, bbox=(100, y0, 460, y0 + 25), font_px=30.0, baseline_px=y0 + 23, kind="body"))
    # bloque con rectángulo diminuto respecto al texto: el reflow no cabe ni a fs mínimo
    block = Block(lines=lines, bbox=(100, 200, 460, 210))
    layout = PageLayout(blocks=[block], img_w=IMG_W, img_h=IMG_H, body_font_px=30.0, rules=[])
    ocr = OcrPage(words=words, img_w=IMG_W, img_h=IMG_H, engine="test")

    cache = FontCache(resolve_font_set("DejaVu Serif"))
    res = rebuild_page(out, src_page, _img(), layout, [], cache, cfg, ocr)
    assert res.action == "rebuilt"
    page = out[0]
    extracted = [w[4] for w in page.get_text("words")]
    assert "palabra" in extracted and "rota" in extracted
