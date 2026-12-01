"""Notas a pie: clasificación por marcador aunque la altura de caja del OCR de
capa sea igual que la del cuerpo, y tamaño propio (más pequeño) al reconstruir."""

from __future__ import annotations

import numpy as np
import pymupdf

from bookrebuilder.core.fonts import resolve_font_set
from bookrebuilder.core.layout import _classify
from bookrebuilder.core.model import Line, RawWord
from bookrebuilder.core.rebuild import FontCache, _place_line
from bookrebuilder.core.renderer import PageImage

S = 72.0 / 300.0


def _line(text, y0, font_px, kind="body"):
    w = RawWord(text=text, x0=100, y0=y0, x1=100 + len(text) * 20, y1=y0 + int(font_px), conf=100.0)
    return Line(words=[w], bbox=(100, y0, w.x1, w.y1), font_px=font_px, baseline_px=y0 + int(font_px) - 4, kind=kind)


def test_nota_al_pie_por_marcador_aunque_mida_igual_que_el_cuerpo():
    ln = _line("* Referencia al titulo de la obra citada", y0=850, font_px=20.0)
    assert _classify(ln, img_h=1000, body_font_px=20.0) == "footnote"
    body = _line("linea normal del parrafo del cuerpo del texto", y0=850, font_px=20.0)
    assert _classify(body, img_h=1000, body_font_px=20.0) == "body"


def test_nota_al_pie_usa_tamano_propio_menor():
    doc = pymupdf.open()
    page = doc.new_page(width=288.0, height=384.0)
    img = PageImage(img=np.full((1600, 1200, 3), 255, np.uint8), sx=S, sy=S, dpi=300.0, source="t")
    cache = FontCache(resolve_font_set("DejaVu Serif"))
    ln = _line("* Referencia al titulo citado aqui", y0=1300, font_px=58.0, kind="footnote")
    _place_line(page, img, ln, cache, "line", body_fs_pt=18.0)
    sizes = [s["size"] for b in page.get_text("dict")["blocks"] for ln2 in b.get("lines", []) for s in ln2["spans"]]
    assert sizes and max(sizes) < 16.0, f"la nota debe ser más pequeña que el cuerpo 18pt: {sizes}"
