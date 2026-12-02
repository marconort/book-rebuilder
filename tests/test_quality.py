"""Tests del gating de salida de evaluate_page (condiciones de SALIDA, PR #2).

La acción "text" vigila, por página: 0 barras fuera de la zona de notas,
recuento de palabras con estilo dentro del umbral y similitud de tokens
contra el propio OCR de entrada. Si no se cumplen, NO se tira la página a
imagen completa: los fallos reparables se reparan in situ (barras retiradas,
estilos excedentes quitados) y la página se reconstruye como texto marcada
REVISAR. El fallback a imagen queda para entrada irrecuperable (0 palabras o
confianza media baja).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.model import Block, Line, OcrPage, PageInfo, PageLayout, RawWord
from bookrebuilder.core.quality import evaluate_page, output_gate_failures

IMG_W, IMG_H = 1000, 1400


def _cfg() -> JobConfig:
    return JobConfig(input_path=Path("in.pdf"), output_path=Path("out.pdf"), mode="balanced").resolved()


def _info() -> PageInfo:
    return PageInfo(
        index=0,
        width_pt=600.0,
        height_pt=840.0,
        rotation=0,
        has_digital_text=False,
        is_blank=False,
        color_mode="gray",
        image_dpi=300.0,
        image_covers_page=True,
        ink_fraction=0.1,
    )


def _word(
    text: str, conf: float = 90.0, x0: int = 0, y0: int = 200, bold: bool = False, italic: bool = False
) -> RawWord:
    return RawWord(text=text, x0=x0, y0=y0, x1=x0 + 50, y1=y0 + 20, conf=conf, bold=bold, italic=italic)


def _ocr(words: list[RawWord]) -> OcrPage:
    return OcrPage(words=words, img_w=IMG_W, img_h=IMG_H, engine="test")


def _layout(words: list[RawWord], rules: list[Line] | None = None, kind: str = "body") -> PageLayout:
    ln = Line(words=words, bbox=(0, 200, 800, 220), font_px=20.0, kind=kind)
    return PageLayout(
        blocks=[Block(lines=[ln], bbox=ln.bbox)], img_w=IMG_W, img_h=IMG_H, body_font_px=20.0, rules=rules or []
    )


def _rule(y0: int) -> Line:
    return Line(words=[], bbox=(100.0, float(y0), 900.0, float(y0 + 3)), kind="rule")


def _body_words(n: int, styled: int = 0) -> list[RawWord]:
    words = [_word(f"pal{i}", x0=i * 60) for i in range(n)]
    for i in range(styled):
        words[i].bold = True
    return words


def test_blank_and_empty_pages():
    cfg = _cfg()
    info = _info()
    info.is_blank = True
    assert evaluate_page(_ocr([]), info, cfg)[0] == "blank"
    info.is_blank = False
    action, notes = evaluate_page(_ocr([]), info, cfg)
    assert action == "image_fallback"
    assert any(n.startswith("REVISAR") for n in notes)


def test_low_confidence_page_falls_back():
    cfg = _cfg()
    words = [_word(f"w{i}", conf=30.0) for i in range(20)]
    action, notes = evaluate_page(_ocr(words), _info(), cfg)
    assert action == "image_fallback"
    assert any("REVISAR" in n for n in notes)


def test_normal_page_is_text():
    cfg = _cfg()
    words = _body_words(100)
    action, _ = evaluate_page(_ocr(words), _info(), cfg, _layout(words))
    assert action == "text"


def test_bar_outside_footnote_zone_is_removed_not_fallback():
    cfg = _cfg()
    words = _body_words(100)
    layout = _layout(words, rules=[_rule(500), _rule(1200)])
    action, notes = evaluate_page(_ocr(words), _info(), cfg, layout)
    assert action == "text"
    assert len(layout.rules) == 1 and layout.rules[0].bbox[1] == 1200.0
    assert any("barra" in n and "REVISAR" in n for n in notes)


def test_bar_inside_footnote_zone_is_allowed():
    cfg = _cfg()
    words = _body_words(100)
    layout = _layout(words, rules=[_rule(1200)])
    action, _ = evaluate_page(_ocr(words), _info(), cfg, layout)
    assert action == "text"


def _multi_line_layout(n_lines: int, styled_lines: int) -> PageLayout:
    lines = []
    for i in range(n_lines):
        w = _word(f"pal{i}", x0=0, y0=200 + i * 40, bold=i < styled_lines)
        lines.append(
            Line(
                words=[w, _word(f"mas{i}", x0=80, y0=200 + i * 40)],
                bbox=(0, 200 + i * 40, 200, 218 + i * 40),
                kind="body",
            )
        )
    return PageLayout(
        blocks=[Block(lines=lines, bbox=(0, 200, 200, 200 + n_lines * 40))], img_w=IMG_W, img_h=IMG_H, body_font_px=20.0
    )


def test_too_many_styled_spans_are_cleaned_not_fallback():
    cfg = _cfg()
    layout = _multi_line_layout(30, styled_lines=25)
    ocr_words = [w for b in layout.blocks for ln in b.lines for w in ln.words]
    action, notes = evaluate_page(_ocr(ocr_words), _info(), cfg, layout)
    assert action == "text"
    from bookrebuilder.core.quality import _styled_span_count

    assert _styled_span_count(layout) <= cfg.out_max_styled_words
    assert any("estilo" in n and "REVISAR" in n for n in notes)


def test_few_styled_spans_allowed():
    cfg = _cfg()
    layout = _multi_line_layout(30, styled_lines=5)
    ocr_words = [w for b in layout.blocks for ln in b.lines for w in ln.words]
    fails = output_gate_failures(_ocr(ocr_words), layout, cfg)
    assert fails == []


def test_low_token_similarity_is_review_note_not_fallback():
    cfg = _cfg()
    ocr_words = _body_words(100)
    layout_words = ocr_words[:60]
    action, notes = evaluate_page(_ocr(ocr_words), _info(), cfg, _layout(layout_words))
    assert action == "text"
    assert any("tokens" in n and "REVISAR" in n for n in notes)


def test_unplaceable_words_below_floor_not_counted_in_token_ref():
    """Palabras con conf < LOW_CONF_FLOOR no pueden colocarse (build_layout las
    descarta): no deben hundir la similitud de tokens ni provocar fallback."""
    cfg = _cfg()
    words = _body_words(100) + [_word(f"basura{i}", conf=1.0, x0=i * 60) for i in range(10)]
    action, notes = evaluate_page(_ocr(words), _info(), cfg, _layout(_body_words(100)))
    assert action == "text"
    assert not any("tokens" in n for n in notes)


def test_header_and_footnote_words_not_counted_as_body_styles():
    cfg = _cfg()
    body = _body_words(100)
    header_words = [_word("ENCABEZADO", x0=0, y0=40, bold=True)]
    layout = _layout(body)
    hdr = Line(words=header_words, bbox=(0, 30, 800, 55), font_px=20.0, kind="header")
    layout.blocks.append(Block(lines=[hdr], bbox=hdr.bbox))
    assert output_gate_failures(_ocr(body + header_words), layout, cfg) == []


def test_low_conf_ratio_is_review_note_not_fallback():
    """low_ratio alto con confianza media sana -> se reconstruye como texto y se
    marca REVISAR (Tarea 6: marcar para revisión, no silenciar ni tirar la página)."""
    cfg = _cfg()
    words = [_word(f"bien{i}", conf=95.0) for i in range(12)] + [_word(f"dudoso{i}", conf=39.0) for i in range(8)]
    action, notes = evaluate_page(_ocr(words), _info(), cfg, _layout(words))
    assert action == "text"
    assert any("REVISAR" in n and "confianza" in n for n in notes)


def test_token_ratio_is_order_insensitive_multiset():
    """La puerta de tokens mide PÉRDIDA de palabras, no orden: el orden del
    layout (cabecera al final, bloques) puede diferir del orden crudo del OCR."""
    from bookrebuilder.core.quality import _token_multiset_ratio

    assert _token_multiset_ratio(["a", "b", "c"], ["c", "b", "a"]) == 1.0
    assert _token_multiset_ratio(["a", "b", "c"], ["a", "b"]) == pytest.approx(2 / 3)
    assert _token_multiset_ratio(["a", "a", "b"], ["a"]) == pytest.approx(1 / 3)


def test_gate_uses_multiset_so_header_last_does_not_fail():
    cfg = _cfg()
    body = _body_words(100)
    layout = _layout(body)
    # la cabecera va al final del orden del layout pero está en el OCR al principio
    hdr = Line(words=[_word("ENCABEZADO", x0=0, y0=40, bold=True)], bbox=(0, 30, 800, 55), font_px=20.0, kind="header")
    layout.blocks.append(Block(lines=[hdr], bbox=hdr.bbox))
    ocr_words = [_word("ENCABEZADO", x0=0, y0=40, bold=True)] + body
    assert output_gate_failures(_ocr(ocr_words), layout, cfg) == []
