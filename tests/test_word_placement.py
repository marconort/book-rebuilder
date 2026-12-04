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


def test_style_spans_follow_each_other_with_one_space():
    """Cabecera con 'shock' en cursiva: con la fuente digital más estrecha que la
    del escaneo, el tramo quedaba lejos y la extracción lo partía en otra línea
    ('18 La doctrina del' / 'shock'); con dos espacios salía 'del  shock'.
    Tramos en versalitas más anchos no deben solaparse."""
    import pymupdf

    from bookrebuilder.core.fonts import resolve_font_set
    from bookrebuilder.core.model import Line, RawWord
    from bookrebuilder.core.rebuild import FontCache, _place_line
    from bookrebuilder.core.renderer import PageImage

    img = PageImage(img=None, sx=0.24, sy=0.24, dpi=300)
    cache = FontCache(resolve_font_set())
    for shock_x0 in (1500, 1050):  # hueco enorme / solape con el tramo anterior
        words = [
            RawWord("18", 200, 100, 260, 150, 95),
            RawWord("La", 300, 100, 360, 150, 95),
            RawWord("doctrina", 400, 100, 700, 150, 95),
            RawWord("del", 740, 100, 1100, 150, 95),
            RawWord("shock", shock_x0, 100, shock_x0 + 200, 150, 95, italic=True),
        ]
        line = Line(words=words, bbox=(200, 100, shock_x0 + 200, 150), font_px=50, baseline_px=140, kind="header")
        doc = pymupdf.open()
        page = doc.new_page(width=600, height=400)
        _place_line(page, img, line, cache, "line")
        text = page.get_text("text").strip()
        assert text == "18 La doctrina del shock", repr(text)
        spans = [s for b in page.get_text("dict")["blocks"] for ln in b["lines"] for s in ln["spans"]]
        assert spans[1]["bbox"][0] >= spans[0]["bbox"][2] - 0.5, "los tramos no se solapan"
