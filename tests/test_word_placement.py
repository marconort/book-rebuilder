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


def test_full_line_is_rejustified_with_exact_right_edge():
    """Línea llena (llega al borde derecho): colocación palabra a palabra con el
    slack distribuido en gaps uniformes -> borde derecho EXACTO en el x1 original
    y tokens separados en la extracción (espacio final real por palabra)."""
    texts = ["uno", "dos", "tres", "agua", "sal"]
    line = _line(texts, gap_px=200)
    page = _render(line)
    words = page.get_text("words")
    assert [w[4] for w in words] == texts
    x1_last = max(w[2] for w in words)
    assert abs(x1_last - line.bbox[2] * S) < 1.5, f"borde derecho {x1_last:.1f} vs original {line.bbox[2] * S:.1f}"
    x0_first = min(w[0] for w in words)
    assert abs(x0_first - line.bbox[0] * S) < 1.5


def test_tight_gaps_fall_back_to_line_placement_and_stay_searchable():
    """Si la fuente renderiza las palabras más anchas que la línea original (slack
    negativo), se usa colocación de línea completa con espacios reales."""
    texts = ["uno", "dos", "tres", "cuatro", "cinco", "seis"]
    line = _line(texts, gap_px=30)
    page = _render(line)
    words = [w[4] for w in page.get_text("words")]
    assert words == texts
