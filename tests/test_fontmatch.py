"""Selección de fuente y tamaño por métrica de tinta (AGENTS.md §3) y resolución
estricta de familias (fc-match ya no acepta sustitutas)."""

from __future__ import annotations

import threading

import pymupdf
import pytest

from bookrebuilder.core import fontmatch as fm
from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.fonts import _stem_is_family, resolve_font_set
from bookrebuilder.core.layout import build_layout
from bookrebuilder.core.ocr import get_engine
from bookrebuilder.core.pipeline import JobCancelled, _prepare_page, run_job
from tests.conftest import scanify

TEXT = (
    "En un lugar de la Mancha, de cuyo nombre no quiero acordarme, no ha mucho tiempo que vivía un hidalgo "
    "de los de lanza en astillero, adarga antigua, rocín flaco y galgo corredor. Una olla de algo más vaca "
    "que carnero, salpicón las más noches, duelos y quebrantos los sábados, lentejas los viernes, algún "
    "palomino de añadidura los domingos, consumían las tres partes de su hacienda. "
) * 2


def _installed(family: str):
    fs = resolve_font_set(family, chain=[])
    return fs if fs.regular is not None and fs.family == family else None


def _scan_with_font(tmp_path, fontfile: str | None, size: float, pages: int = 1):
    text_pdf = tmp_path / "o.pdf"
    scan_pdf = tmp_path / "s.pdf"
    doc = pymupdf.open()
    kw = {"fontname": "F0", "fontfile": fontfile} if fontfile else {"fontname": "tiro"}
    for _ in range(pages):
        page = doc.new_page(width=595, height=842)
        page.insert_textbox(pymupdf.Rect(72, 72, 523, 770), TEXT, fontsize=size, **kw)
    doc.save(str(text_pdf))
    doc.close()
    scanify(text_pdf, scan_pdf)
    return scan_pdf


def _body_words(scan_pdf):
    cfg = JobConfig(input_path=scan_pdf).resolved()
    src = pymupdf.open(scan_pdf)
    work, _, _, gray = _prepare_page(src, 0, cfg)
    src.close()
    ocr = get_engine("auto").run(gray, "spa")
    layout = build_layout(ocr, None, min_conf=40)
    lines = [ln for b in layout.blocks for ln in b.lines]
    return fm.samples_from_lines(lines), [ln.text for ln in lines], work.sy


def test_stem_is_family_rejects_other_families():
    assert _stem_is_family("LiberationSerif-Regular", "liberationserif")
    assert _stem_is_family("DejaVuSerif", "dejavuserif")
    assert _stem_is_family("Gelasio[wght]", "gelasio")
    assert not _stem_is_family("NotoSerifCJK-Medium", "notoserif")
    assert not _stem_is_family("DejaVuSerifCondensed-Bold", "dejavuserif")


def test_missing_family_is_not_replaced_by_fontconfig_substitute():
    fs = resolve_font_set("Fuente Que No Existe 123", chain=[])
    assert fs.regular is None


def test_unknown_font_auto_mode_rejected(tmp_path):
    with pytest.raises(ValueError):
        JobConfig(input_path=tmp_path / "x.pdf", font_auto="magia").resolved()


def test_ink_metrics_descender_and_xheight():
    m = fm._ink_metrics(None)
    m.ensure(set("xhp"))
    assert m.ink["p"].bottom < -0.1
    assert m.ink["h"].top > m.ink["x"].top > 0.3


@pytest.mark.parametrize(
    ("source_family", "size"),
    [("DejaVu Serif", 10.0), ("Liberation Serif", 11.0)],
)
def test_metric_picks_source_family_and_measures_size(tmp_path, source_family, size):
    src_fs = _installed(source_family)
    if src_fs is None:
        pytest.skip(f"{source_family} no instalada")
    words, texts, sy = _body_words(_scan_with_font(tmp_path, str(src_fs.regular), size))
    assert len(words) >= fm.MIN_WORDS_DOCUMENT
    selector = fm.FontSelector()
    ranked = selector._rank(words, texts)
    assert ranked and ranked[0].fontset.regular == src_fs.regular
    size_pt = fm.estimate_size_px(ranked[0].metrics, words) * sy
    assert abs(size_pt / size - 1) < 0.03


def test_selector_does_not_switch_without_enough_words():
    selector = fm.FontSelector()
    default = selector.current
    selector.choose_document([fm.WordSample("palabra", 100, 30)] * 5, [], ["palabra"])
    assert selector.current is default
    assert any("mínimo" in n for n in selector.notes)


def test_fixed_font_is_respected_and_missing_one_reported():
    missing = fm.FontSelector(fixed_family="Fuente Que No Existe 123")
    assert missing.auto_body
    assert any(n.startswith("REVISAR") for n in missing.notes)
    dejavu = _installed("DejaVu Serif")
    if dejavu is not None:
        fixed = fm.FontSelector(fixed_family="DejaVu Serif")
        assert not fixed.auto_body
        fixed.choose_document([fm.WordSample("palabra", 100, 30)] * 50, [], ["palabra"])
        assert fixed.current.regular == dejavu.regular


def test_pipeline_size_fonts_subset_and_report(tmp_path):
    lib = _installed("Liberation Serif")
    if lib is None:
        pytest.skip("Liberation Serif no instalada")
    scan = _scan_with_font(tmp_path, None, 11.0, pages=2)
    out_pdf = tmp_path / "out.pdf"
    rep = run_job(JobConfig(input_path=scan, output_path=out_pdf, workers=2, overwrite=True))
    assert rep.pages_rebuilt == 2
    assert any("tamaño de cuerpo medido" in n for n in rep.font_notes)
    assert "Tipografía" in rep.to_text()
    with pymupdf.open(out_pdf) as doc:
        sizes = [
            s["size"]
            for b in doc[0].get_text("dict")["blocks"]
            if b["type"] == 0
            for ln in b["lines"]
            for s in ln["spans"]
        ]
        fonts = doc[0].get_fonts()
    med = sorted(sizes)[len(sizes) // 2]
    assert abs(med / 11.0 - 1) < 0.04, med
    assert fonts and all("+" in f[3] for f in fonts if f[1] in ("ttf", "cff", "otf")), fonts


def test_cancel_event_aborts_without_writing_output(tmp_path, scanned_pdf):
    scan, _ = scanned_pdf
    out_pdf = tmp_path / "cancelado.pdf"
    ev = threading.Event()
    ev.set()
    with pytest.raises(JobCancelled):
        run_job(JobConfig(input_path=scan, output_path=out_pdf, workers=1), cancel_event=ev)
    assert not out_pdf.exists()
