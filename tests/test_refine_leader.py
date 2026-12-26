"""R10d — re-OCR de entradas de índice completas antes de recortes de imagen.

La lógica se prueba con un motor simulado (no hace falta Tesseract): una
entrada con palabras de baja confianza se re-OCRa a 3x y sus palabras quedan
limpias (sin recorte); si el re-OCR también falla, la palabra cae al recorte
como antes. Los motores de caja por línea (una sola caja por entrada) no
aplican el refinado.
"""

from __future__ import annotations

import numpy as np

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.model import Line, OcrPage, PageLayout, RawWord
from bookrebuilder.core.pipeline import _refine_leader_entries


class _FakeEngine:
    """Motor simulado: devuelve las palabras prefijadas por página."""

    name = "fake"

    def __init__(self, pages: list[OcrPage]):
        self.pages = pages
        self.calls = 0

    def run(self, image, language, psm=None):
        self.calls += 1
        page = self.pages[min(self.calls - 1, len(self.pages) - 1)]
        page.img_w = image.shape[1] * 3
        page.img_h = image.shape[0] * 3
        return page


def _layout_with_entry(low_conf_words: list[RawWord]) -> PageLayout:
    line = Line(
        words=low_conf_words,
        bbox=(
            float(min(w.x0 for w in low_conf_words)),
            float(min(w.y0 for w in low_conf_words)),
            float(max(w.x1 for w in low_conf_words)),
            float(max(w.y1 for w in low_conf_words)),
        ),
        baseline_px=float(max(w.y1 for w in low_conf_words)) - 2.0,
        kind="body",
    )
    # LeaderRun simulado: solo necesita existir para que la línea cuente como entrada
    from types import SimpleNamespace

    line.leader = SimpleNamespace(
        x0=400.0, x1=600.0, cy=50.0, dot_h=2.0, pitch=8.0, xs=[401.0, 599.0], attached=True, tail_bbox=None
    )
    block = SimpleNamespace(lines=[line])
    return PageLayout(blocks=[block], rules=[], body_font_px=10.0, img_w=700, img_h=100)


def _cfg(tmp_path):
    return JobConfig(input_path=tmp_path / "a.pdf", output_path=tmp_path / "b.pdf").resolved()


def test_low_conf_entry_is_refined_and_words_replaced(tmp_path):
    bad = [
        RawWord(text="Agradecimientos", x0=50, y0=40, x1=200, y1=54, conf=30.0, low_conf=True),
        RawWord(text="15", x0=640, y0=40, x1=660, y1=54, conf=95.0),
    ]
    layout = _layout_with_entry(bad)
    # el re-OCR a 3x devuelve la entrada limpia, en coordenadas del recorte (x3)
    # recorte: pad=4 -> px0=46, py0=36; las palabras caen en (50-46)*3=12, (40-36)*3=12
    good = OcrPage(
        words=[
            RawWord(text="Agradecimientos", x0=12, y0=12, x1=450, y1=54, conf=95.0),
            RawWord(text="15", x0=1782, y0=12, x1=1842, y1=54, conf=96.0),
        ],
        img_w=2100,
        img_h=200,
    )
    engine = _FakeEngine([good])
    gray = np.full((100, 700), 250, np.uint8)
    fixed = _refine_leader_entries(engine, gray, layout, _cfg(tmp_path))
    assert fixed == 1
    assert engine.calls == 1
    assert [w.text for w in layout.blocks[0].lines[0].words] == ["Agradecimientos", "15"]
    assert all(not w.low_conf for w in layout.blocks[0].lines[0].words)
    w0 = layout.blocks[0].lines[0].words[0]
    assert w0.x0 == 50 and w0.y0 == 40  # mapeado de vuelta al marco exacto de la página
    assert abs(w0.x0 - 50) < 60  # mapeado de vuelta al marco de la página


def test_failed_refine_keeps_words_for_crop(tmp_path):
    bad = [
        RawWord(text="dudosa", x0=50, y0=40, x1=100, y1=54, conf=30.0, low_conf=True),
        RawWord(text="22", x0=640, y0=40, x1=660, y1=54, conf=95.0),
    ]
    layout = _layout_with_entry(bad)
    worse = OcrPage(words=[RawWord(text="todo", x0=100, y0=100, x1=500, y1=150, conf=40.0)], img_w=700, img_h=200)
    engine = _FakeEngine([worse])
    fixed = _refine_leader_entries(engine, np.full((100, 700), 250, np.uint8), layout, _cfg(tmp_path))
    assert fixed == 0  # conf < 70: no se acepta; la palabra caerá al recorte como antes
    assert layout.blocks[0].lines[0].words == bad


def test_line_box_engine_is_skipped(tmp_path):
    bad = [
        RawWord(text="entrada", x0=50, y0=40, x1=300, y1=54, conf=30.0, low_conf=True),
        RawWord(text="33", x0=640, y0=40, x1=660, y1=54, conf=95.0),
    ]
    layout = _layout_with_entry(bad)
    one_box = OcrPage(
        words=[RawWord(text="entrada entera 33", x0=100, y0=100, x1=2000, y1=150, conf=95.0)], img_w=2100, img_h=200
    )
    engine = _FakeEngine([one_box])
    fixed = _refine_leader_entries(engine, np.full((100, 700), 250, np.uint8), layout, _cfg(tmp_path))
    assert fixed == 0  # una sola caja = motor por líneas: no aplica
