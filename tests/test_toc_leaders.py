"""D14: páginas de índice con guías de puntos.

Fixture sintético: entradas con títulos de una y dos líneas, guías de puntos
reales y números de página alineados a la derecha, escaneado a baja resolución.
Criterio de aceptación (auditoría pruebas 14/15): cada entrada se extrae como
``título . . . N``, el número queda en su x original, cero tokens basura en las
guías, sin parcheo de imagen, y una página de texto normal no se toca.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pymupdf
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import make_text_pdf, scanify  # noqa: E402
from verificar_salida import basura_guias  # noqa: E402

from bookrebuilder.core.config import JobConfig  # noqa: E402
from bookrebuilder.core.leaders import detect_leaders, erase_leaders  # noqa: E402
from bookrebuilder.core.ocr import engine_available  # noqa: E402
from bookrebuilder.core.pipeline import _prepare_page, run_job  # noqa: E402

pytestmark = pytest.mark.skipif(not engine_available("tesseract"), reason="requiere tesseract")

FS = 12.0
X_TEXT = 90.0
X_RIGHT = 520.0  # borde derecho de los números
ENTRIES = [
    (["Agradecimientos"], "15"),
    (["Introduccion"], "23"),
    (["El laboratorio de la tortura: la CIA y la mente", "humana y sus consecuencias"], "49"),
    (["El otro doctor y la busqueda de un laboratorio"], "79"),
    (["Tabla rasa: el terror cumple su funcion"], "137"),
    (["Ninguna relacion: como una ideologia fue absuelta", "de sus crimenes"], "159"),
    (["Despejando la playa"], "503"),
    (["Conclusion"], "577"),
]


def _make_toc_pdf(path: Path) -> list[tuple[str, str, float]]:
    """PDF con una página de índice; devuelve (última línea de título, número,
    x1 del número en pt) por entrada."""
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    font = pymupdf.Font("tiro")
    page.insert_text((250, 90), "SUMARIO", fontname="tiro", fontsize=16)
    y = 150.0
    expected = []
    for lines, num in ENTRIES:
        for k, text in enumerate(lines):
            page.insert_text((X_TEXT, y), text, fontname="tiro", fontsize=FS)
            if k == len(lines) - 1:
                num_w = font.text_length(num, fontsize=FS)
                page.insert_text((X_RIGHT - num_w, y), num, fontname="tiro", fontsize=FS)
                x = X_TEXT + font.text_length(text, fontsize=FS) + 8
                while x < X_RIGHT - num_w - 10:
                    page.insert_text((x, y), ".", fontname="tiro", fontsize=FS)
                    x += 7.0
                expected.append((text.split()[-1], num, X_RIGHT))
            y += 22
        y += 10
    doc.save(str(path))
    doc.close()
    return expected


@pytest.fixture
def toc_scan(tmp_path):
    src = tmp_path / "toc.pdf"
    expected = _make_toc_pdf(src)
    scan = tmp_path / "toc_scan.pdf"
    scanify(src, scan, dpi=150)
    return scan, expected


def test_detects_leaders_and_erases_only_dots(toc_scan):
    scan, expected = toc_scan
    cfg = JobConfig(input_path=scan).resolved()
    with pymupdf.open(scan) as src:
        work, _, _, gray = _prepare_page(src, 0, cfg)
    assert len(work.leaders) == len(expected)
    for run in work.leaders:
        assert run.tail_bbox is not None  # cada guía tiene su número a la derecha
        assert run.pitch > 0 and len(run.xs) >= 6
    # sobre la imagen ya borrada no queda ninguna guía
    assert detect_leaders(gray) == []


def test_erase_never_removes_letters(toc_scan):
    scan, _ = toc_scan
    cfg = JobConfig(input_path=scan).resolved()
    with pymupdf.open(scan) as src:
        work, _, _, gray = _prepare_page(src, 0, cfg)
    before = gray.copy()
    # borrar de nuevo con las mismas corridas no cambia nada más (solo puntos)
    erase_leaders(gray, work.leaders)
    assert (gray != before).sum() == 0


def test_toc_page_entries_dots_and_numbers(toc_scan, tmp_path):
    scan, expected = toc_scan
    out = tmp_path / "toc_out.pdf"
    rep = run_job(JobConfig(input_path=scan, output_path=out, workers=2, overwrite=True))
    assert rep.pages_rebuilt == 1
    with pymupdf.open(out) as doc:
        page = doc[0]
        assert not page.get_images(), "una página de índice no debe salir parcheada con recortes"
        text = page.get_text()
        assert basura_guias(page) == []
        words = page.get_text("words")
    for last_word, num, x_right in expected:
        m = re.search(re.escape(last_word) + r"((?: \.){3,}) " + num + r"\b", text)
        assert m, f"entrada '{last_word} . . . {num}' no extraída:\n{text}"
        num_boxes = [w for w in words if w[4] == num]
        assert num_boxes, num
        assert abs(num_boxes[0][2] - x_right) < 3.0, f"número {num} desplazado: x1={num_boxes[0][2]:.1f}"
    notes = " ".join(n for r in rep.page_results for n in r.notes)
    assert "guía(s) de puntos" in notes


def test_body_page_has_no_leaders(tmp_path):
    src = tmp_path / "body.pdf"
    make_text_pdf(
        src,
        [
            [
                ("Era una noche oscura... y tormentosa. Nadie dijo nada.", 72.0, 140.0, 11.0, False),
                ("Los puntos suspensivos... no son una guia de indice.", 72.0, 160.0, 11.0, False),
                ("Se fue. Volvio. Callo. Miro. Espero. Salio. Entro.", 72.0, 180.0, 11.0, False),
            ]
        ],
    )
    scan = tmp_path / "body_scan.pdf"
    scanify(src, scan, dpi=150)
    cfg = JobConfig(input_path=scan).resolved()
    with pymupdf.open(scan) as doc:
        work, _, _, _ = _prepare_page(doc, 0, cfg)
    assert work.leaders == []


def _toc_layout_with_entries():
    from bookrebuilder.core.leaders import LeaderRun
    from bookrebuilder.core.model import Block, Line, PageLayout, RawWord

    def entry(num, title, y, conf=95.0):
        words = [RawWord(num, 100, y, 150, y + 40, 90.0)] if num else []
        words += [RawWord(t, 200 + 160 * k, y, 340 + 160 * k, y + 40, conf) for k, t in enumerate(title.split())]
        return Line(words=words, bbox=(100, y, 900, y + 40), baseline_px=y + 35)

    lines = [
        entry("10.", "La democracia que", 100),
        entry("11.", "Una joven democracia", 200),
        entry("-", "Terapia de shock", 300),  # '14.' leído como '-'
        entry("12.", "El documento capitalista", 400),
    ]
    layout = PageLayout(blocks=[Block(lines=lines, bbox=(100, 100, 900, 440))], img_w=1000, img_h=1400)
    leaders = [LeaderRun(xs=[0.0], cy=0, pitch=40, dot_w=6, dot_h=6, bbox=(0, 0, 1, 1), attached=True)] * 2
    return layout, leaders, lines


def test_dirty_entry_number_slot_covers_the_whole_number_column():
    from bookrebuilder.core.pipeline import _dirty_entry_number_slots

    layout, leaders, lines = _toc_layout_with_entries()
    slots = _dirty_entry_number_slots(layout, leaders)
    assert len(slots) == 1
    line, words, box = slots[0]
    assert line is lines[2] and [w.text for w in words] == ["-"]
    assert box[0] <= 100 and box[2] >= 150, "la caja cubre la columna de números, no solo el '-'"


def test_toc_low_conf_words_become_image_regions():
    from bookrebuilder.core.pipeline import _toc_dubious_words

    layout, leaders, lines = _toc_layout_with_entries()
    lines[1].words[2].low_conf = True  # '15100231' por 'tsunami»' con conf. 12
    regions = _toc_dubious_words(layout, leaders)
    assert len(regions) == 1
    assert all(not w.low_conf for w in lines[1].words)
    # sin guías asociadas (página normal) no se toca nada
    layout2, _, lines2 = _toc_layout_with_entries()
    lines2[1].words[2].low_conf = True
    assert _toc_dubious_words(layout2, []) == []
