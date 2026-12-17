"""Calibración global de ancho del cuerpo (un único escalar por página).

Si la fuente digital es más estrecha que la del escaneo, las líneas completas
quedan cortas respecto al borde derecho original. `_calibrate_body_width` escala
el tamaño del cuerpo una sola vez por página (mediana de target/rendered, clamp
[0,90, 1,12]) para que el borde derecho cuadre, sin ruido de tamaño línea a línea."""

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


def test_full_line_is_stretched_toward_original_right_edge():
    cfg = JobConfig(input_path="in.pdf", output_path="out.pdf", engine="auto").resolved()
    doc = pymupdf.open()
    src_page = doc.new_page(width=IMG_W * S, height=IMG_H * S)
    out = pymupdf.open()

    words = [RawWord(text="abc", x0=100 + i * 100, y0=200, x1=130 + i * 100, y1=240, conf=95.0) for i in range(4)]
    # ancho original de la línea: 400 px = 96 pt; renderizado a fs 10 son ~80 pt
    line = Line(words=words, bbox=(100, 200, 500, 240), font_px=42.0, baseline_px=238, kind="body")
    layout = PageLayout(blocks=[Block(lines=[line], bbox=line.bbox)], img_w=IMG_W, img_h=IMG_H, body_font_px=42.0)
    ocr = OcrPage(words=words, img_w=IMG_W, img_h=IMG_H, engine="test")

    cache = FontCache(resolve_font_set("DejaVu Serif"))
    rebuild_page(out, src_page, _img(), layout, [], cache, cfg, ocr)
    page = out[0]
    x1 = max(s["bbox"][2] for b in page.get_text("dict")["blocks"] for ln in b.get("lines", []) for s in ln["spans"])
    target_x1 = 500 * S
    # sin calibración el ancho renderizado (~80 pt) dejaría x1 en ~104 pt
    assert x1 > target_x1 - 12.0, f"x1={x1:.1f} demasiado lejos del borde original {target_x1:.1f}"
