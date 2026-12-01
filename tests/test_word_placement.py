"""Regresión anti-soldadura (R2): la colocación palabra a palabra solo se usa
cuando cada palabra renderizada cabe en el hueco hasta la x0 de la siguiente;
si no, se coloca la línea completa con espacios reales y la extracción del PDF
sigue devolviendo tokens separados (el texto sigue siendo buscable)."""

from __future__ import annotations

import numpy as np
import pymupdf

from bookrebuilder.core.fonts import resolve_font_set
from bookrebuilder.core.model import Line, RawWord
from bookrebuilder.core.rebuild import FontCache, _place_line
from bookrebuilder.core.renderer import PageImage

DPI = 300.0
S = 72.0 / DPI
IMG_W, IMG_H = 1200, 1600


def _img() -> PageImage:
    arr = np.full((IMG_H, IMG_W, 3), 255, np.uint8)
    return PageImage(img=arr, sx=S, sy=S, ox=0.0, oy=0.0, dpi=DPI, source="test")


def _line(texts: list[str], gap_px: int, y0: int = 200) -> Line:
    words = []
    x = 100
    for t in texts:
        w_px = max(10, int(len(t) * 22))
        words.append(RawWord(text=t, x0=x, y0=y0, x1=x + w_px, y1=y0 + 40, conf=95.0))
        x += gap_px
    x1 = words[-1].x1
    return Line(words=words, bbox=(100, y0, x1, y0 + 40), font_px=50.0, baseline_px=y0 + 38, kind="body")


def _render(line: Line) -> pymupdf.Page:
    doc = pymupdf.open()
    page = doc.new_page(width=IMG_W * S, height=IMG_H * S)
    cache = FontCache(resolve_font_set("DejaVu Serif"))
    _place_line(page, _img(), line, cache, "line", body_fs_pt=12.0, justify_right_px=line.bbox[2])
    return page


def test_tight_gaps_fall_back_to_line_placement_and_stay_searchable():
    texts = ["uno", "dos", "tres", "cuatro", "cinco", "seis"]
    line = _line(texts, gap_px=30)  # la fuente renderiza cada palabra mas ancha que 30 px
    page = _render(line)
    words = [w[4] for w in page.get_text("words")]
    assert words == texts


def test_wide_gaps_use_word_placement_at_original_x():
    texts = ["uno", "dos", "tres", "agua", "sal"]
    line = _line(texts, gap_px=200)
    page = _render(line)
    words = page.get_text("words")
    assert [w[4] for w in words] == texts
    x0s = [w[0] for w in words]
    for got, w in zip(x0s, line.words, strict=True):
        assert abs(got - w.x0 * S) < 2.0


def test_small_overlap_keeps_word_placement_and_still_separates_tokens():
    """Solape leve (~0,5 pt por palabra) permitido: se conserva la justificación
    (x originales) y aun así la extracción separa tokens gracias al espacio
    final real que se inserta con cada palabra en modo palabra."""
    import pymupdf

    from bookrebuilder.core.fonts import resolve_font_set

    font = pymupdf.Font(fontfile=str(resolve_font_set("DejaVu Serif").regular))
    fs = 12.0
    texts = ["uno", "dos", "tres", "agua", "sal"]
    words = []
    x = 100.0  # px
    y0 = 200
    for t in texts:
        w_px = max(10, int(len(t) * 22))
        x0 = round(x)
        words.append(RawWord(text=t, x0=x0, y0=y0, x1=x0 + w_px, y1=y0 + 40, conf=95.0))
        x += font.text_length(t, fontsize=fs) / S - 0.3 / S  # solape de ~0,3 pt
    line = Line(words=words, bbox=(100, y0, words[-1].x1, y0 + 40), font_px=50.0, baseline_px=y0 + 38, kind="body")
    page = _render(line)
    extracted = page.get_text("words")
    assert [w[4] for w in extracted] == texts
    x0s = [w[0] for w in extracted]
    for got, w in zip(x0s, line.words, strict=True):
        assert abs(got - w.x0 * S) < 2.0
