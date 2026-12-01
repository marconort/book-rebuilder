"""Tests de regresión tras la re-evaluación externa (intento 2 peor que intento 1):

R1: en una página de texto plano, <1 % de las palabras deben marcarse con estilo
    (negrita/cursiva) falso.
R2: los spans de estilo deben emitir espacios reales: el texto extraído del PDF
    reconstruido debe contener las palabras como tokens separados (buscable).
"""

from __future__ import annotations

import cv2
import numpy as np
import pymupdf

from bookrebuilder.core.fonts import resolve_font_set
from bookrebuilder.core.layout import build_layout
from bookrebuilder.core.model import Line, OcrPage, RawWord
from bookrebuilder.core.rebuild import FontCache, _place_line
from bookrebuilder.core.renderer import PageImage


def _plain_page_binary(n_lines=20, n_words=8):
    h, w = 1400, 1000
    binary = np.zeros((h, w), np.uint8)
    words = []
    y = 100
    for li in range(n_lines):
        x = 100
        for wi in range(n_words):
            text = f"palabra{li}{wi}" if wi % 3 else ["de", "el", "y", "en", "a"][wi % 5]
            cv2.putText(binary, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.9, 255, 2)
            tw = int(cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.9, 2)[0][0])
            words.append(RawWord(text=text, x0=x, y0=y - 30, x1=x + tw, y1=y + 8, conf=95))
            x += tw + 18
        y += 50
    return binary, words, w, h


def test_plain_page_has_less_than_1pct_styled_words():
    binary, words, w, h = _plain_page_binary()
    ocr = OcrPage(words=words, img_w=w, img_h=h)
    layout = build_layout(ocr, binary=binary, min_conf=40.0)
    all_words = [wd for b in layout.blocks for ln in b.lines for wd in ln.words]
    styled = [wd for wd in all_words if wd.bold or wd.italic]
    assert len(all_words) > 100
    assert len(styled) / len(all_words) < 0.01, f"{len(styled)}/{len(all_words)} palabras con estilo falso"


def test_spans_emit_real_spaces_so_text_stays_searchable():
    fs = resolve_font_set("DejaVu Serif")
    assert fs.regular is not None, "se necesita DejaVu Serif para el test"
    cache = FontCache(fs)
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    img = PageImage(img=np.zeros((3508, 2480, 3), np.uint8), sx=72 / 300, sy=72 / 300, dpi=300.0)
    words = [
        RawWord(text="Necesito", x0=300, y0=400, x1=450, y1=440, conf=95),
        RawWord(text="esa", x0=460, y0=400, x1=500, y1=440, conf=95, bold=True),
        RawWord(text="costumbre", x0=510, y0=400, x1=650, y1=440, conf=95, italic=True),
        RawWord(text="para", x0=660, y0=400, x1=720, y1=440, conf=95),
    ]
    line = Line(words=words, bbox=(300, 400, 720, 440), font_px=40, baseline_px=435)
    _place_line(page, img, line, cache, "line", body_fs_pt=12.0)
    text = page.get_text()
    tokens = text.split()
    for expected in ("Necesito", "esa", "costumbre", "para"):
        assert expected in tokens, f"{expected!r} no aparece como token separado en {tokens!r}"
    doc.close()


def test_e2e_extracted_tokens_match_ocr_words(scanned_pdf, tmp_path):
    from bookrebuilder.core.config import JobConfig
    from bookrebuilder.core.pipeline import run_job

    scan_pdf, text_pdf = scanned_pdf
    out_pdf = tmp_path / "out.pdf"
    cfg = JobConfig(input_path=scan_pdf, output_path=out_pdf, engine="auto", pages={1}, overwrite=True)
    rep = run_job(cfg)
    ocr_words = rep.page_results[0].words
    with pymupdf.open(out_pdf) as dst:
        extracted = len(dst[0].get_text("words"))
    assert extracted >= 0.8 * ocr_words, f"extraídas {extracted} de {ocr_words} palabras OCR (¿se fusionan spans?)"
    with pymupdf.open(text_pdf) as orig:
        orig_tokens = set(orig[0].get_text().split())
    with pymupdf.open(out_pdf) as dst:
        out_tokens = set(dst[0].get_text().split())
    common = orig_tokens & out_tokens
    assert len(common) >= 0.5 * len(orig_tokens), "la mayoría de palabras del original deberían ser buscables"
