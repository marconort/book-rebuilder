"""Tests del agrupado geométrico de palabras en líneas y bloques."""

from __future__ import annotations

from bookrebuilder.core.layout import build_layout, group_lines
from bookrebuilder.core.model import OcrPage, RawWord


def _word(text, x0, y0, x1, y1, conf=95.0):
    return RawWord(text=text, x0=x0, y0=y0, x1=x1, y1=y1, conf=conf)


def test_group_lines_two_columns():
    words = []
    for y in (100, 140, 180):
        words += [_word("izq", 100, y, 160, y + 30), _word("col", 140, y, 200, y + 30)]
        words += [_word("der", 400, y, 460, y + 30), _word("col", 440, y, 500, y + 30)]
    lines = group_lines(words)
    assert len(lines) == 6
    for ln in lines:
        assert len(ln.words) == 2
    assert all(ln.font_px > 0 for ln in lines)
    assert all(ln.bbox[1] < ln.baseline_px <= ln.bbox[3] for ln in lines)


def test_build_layout_blocks_and_order():
    words = []
    for y in (100, 140, 180):
        words += [_word("a", 100, y, 150, y + 28), _word("b", 160, y, 210, y + 28)]
        words += [_word("c", 400, y, 450, y + 28), _word("d", 460, y, 510, y + 28)]
    title = [_word("TITULO", 200, 40, 390, 78)]
    ocr = OcrPage(words=words + title, img_w=600, img_h=800, engine="test")
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    assert len(layout.blocks) == 3
    assert layout.blocks[0].lines[0].kind == "title"
    body_kinds = [ln.kind for b in layout.blocks[1:] for ln in b.lines]
    assert set(body_kinds) == {"body"}
    assert layout.body_font_px > 0


def test_low_conf_words_filtered():
    words = [_word("bien", 100, 100, 150, 128, conf=90), _word("mal", 160, 100, 200, 128, conf=10)]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    all_words = [w for b in layout.blocks for ln in b.lines for w in ln.words]
    assert [w.text for w in all_words] == ["bien"]


def test_page_number_classification():
    words = [_word("42", 280, 760, 310, 790, conf=99)]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    assert layout.blocks[0].lines[0].kind in ("page_number", "footer")
