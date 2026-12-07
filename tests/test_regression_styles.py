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


def test_justified_body_line_places_words_at_original_x():
    """Una línea de cuerpo que llega al borde derecho común se coloca palabra a
    palabra re-justificada (gaps uniformes con la fuente digital: borde derecho
    exacto y tokens separados); una línea corta sigue en colocación de línea."""
    fs = resolve_font_set("DejaVu Serif")
    assert fs.regular is not None
    cache = FontCache(fs)
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    img = PageImage(img=np.zeros((3508, 2480, 3), np.uint8), sx=72 / 300, sy=72 / 300, dpi=300.0)
    font = pymupdf.Font(fontfile=str(fs.regular))
    words = []
    x = 300.0
    for t in ("linea", "de", "texto", "justificado"):
        w_px = font.text_length(t, fontsize=12.0) / img.sx
        words.append(RawWord(text=t, x0=int(x), y0=400, x1=int(x + w_px), y1=440, conf=95))
        x += w_px + 50  # hueco de ~12pt entre palabras (justificación del original)
    line = Line(words=words, bbox=(300, 400, int(x), 440), font_px=40, baseline_px=435)
    _place_line(page, img, line, cache, "line", body_fs_pt=12.0, justify_right_px=line.bbox[2])
    got = {w[4]: (w[0], w[2]) for w in page.get_text("words")}
    for w in words:
        assert w.text in got, f"{w.text!r} no está como token aparte: {list(got)}"
    # re-justificación: borde izquierdo y derecho exactos, palabras dentro de la línea
    assert abs(min(v[0] for v in got.values()) - line.bbox[0] * img.sx) < 1.5
    assert abs(max(v[1] for v in got.values()) - line.bbox[2] * img.sx) < 1.5
    for w in words:
        x0, _ = got[w.text]
        assert line.bbox[0] * img.sx - 1.5 <= x0 <= line.bbox[2] * img.sx
    # línea corta (no llega al borde derecho): colocación de línea, tokens separados
    short = [
        RawWord(text="fin", x0=300, y0=500, x1=340, y1=540, conf=95),
        RawWord(text="de", x0=360, y0=500, x1=390, y1=540, conf=95),
        RawWord(text="parrafo.", x0=410, y0=500, x1=500, y1=540, conf=95),
    ]
    line2 = Line(words=short, bbox=(300, 500, 500, 540), font_px=40, baseline_px=535)
    _place_line(page, img, line2, cache, "line", body_fs_pt=12.0, justify_right_px=750.0)
    tokens = page.get_text().split()
    for t in ("fin", "de", "parrafo."):
        assert t in tokens, f"{t!r} no aparece como token separado en {tokens!r}"
    doc.close()


def test_embedded_italic_title_with_short_word_on_ink_mask(tmp_path):
    """'logo' de "No logo" (cursiva incrustada) debe salir en cursiva: la
    inclinación se mide sobre la TINTA (sobre el halo medía 0,00). El resto de la
    página plana no puede pasar del 1 % de estilos (protección contra falsas
    cursivas)."""
    from bookrebuilder.core.config import JobConfig
    from bookrebuilder.core.pipeline import run_job
    from tests.conftest import scanify

    src = tmp_path / "t.pdf"
    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    plain = "mi leal editora y fiel defensora de la obra desde hace muchos años y me sigue"
    y = 100.0
    for k in range(24):
        if k == 10:
            x = 72.0
            for text, font in (
                ("editora y fiel defensora desde ", "tiro"),
                ("No logo", "tiit"),
                (" y me sigue", "tiro"),
            ):
                page.insert_text((x, y), text, fontname=font, fontsize=11)
                x += pymupdf.Font(font).text_length(text, fontsize=11)
        else:
            page.insert_text((72.0, y), plain, fontname="tiro", fontsize=11)
        y += 18
    doc.save(str(src))
    doc.close()
    scan = tmp_path / "s.pdf"
    scanify(src, scan)
    out = tmp_path / "o.pdf"
    run_job(JobConfig(input_path=scan, output_path=out, workers=2, overwrite=True))
    with pymupdf.open(out) as d:
        spans = [s for b in d[0].get_text("dict")["blocks"] if b["type"] == 0 for ln in b["lines"] for s in ln["spans"]]
    styled = [s["text"].strip() for s in spans if "Italic" in s["font"] or "Bold" in s["font"]]
    assert any("logo" in t for t in styled), styled
    words = sum(len(s["text"].split()) for s in spans)
    false_styled = sum(len(t.split()) for t in styled if "logo" not in t and t != "No")
    assert false_styled / words < 0.01, styled


def test_short_word_italic_needs_own_slant_and_italic_neighbour(monkeypatch):
    """Palabra de 2 letras: cursiva solo si su PROPIA inclinación pasa el umbral
    y es contigua a una palabra en cursiva ('No' de "No logo" sí; 'yo' aislado
    no; 'al' de "al Guardian", recto, tampoco aunque esté junto a la cursiva)."""
    from bookrebuilder.core import layout as L

    slants = {"desde": 0.0, "No": 0.15, "logo": 0.25, "yo": 0.15, "al": 0.0, "Guardian": 0.25, "y": 0.0}

    def fake_slant(_binary, bbox):
        return 0.0 if bbox[2] - bbox[0] > 900 else slants[words_by_x[bbox[0]]]

    texts = ["desde", "No", "logo", "y", "yo", "al", "Guardian"]
    words = [RawWord(t, 100 + 120 * k, 100, 200 + 120 * k, 140, 95) for k, t in enumerate(texts)]
    words_by_x = {w.x0: w.text for w in words}
    line = Line(words=words, bbox=(100, 100, 1100, 140))
    monkeypatch.setattr(L, "_line_slant", fake_slant)
    L.mark_italic([line], np.zeros((10, 10), np.uint8))
    got = {w.text: w.italic for w in words}
    assert got["No"] and got["logo"] and got["Guardian"]
    assert not got["yo"] and not got["al"] and not got["desde"]


def test_upright_words_inside_italic_line_go_back_to_roman(monkeypatch):
    """p7 del extracto: 'Night Draws Near, de Anthony Shadid; Imperial Life' es una
    línea con inclinación global de cursiva, pero 'de Anthony Shadid;' mide 0,00
    palabra a palabra: vuelven a redonda (solo si otras palabras de la línea sí
    miden cursiva; sin contraste, la línea entera sigue en cursiva)."""
    from bookrebuilder.core import layout as L

    slants = {"Night": 0.2, "Near,": 0.2, "de": 0.0, "Anthony": 0.0, "Shadid;": 0.0, "Imperial": 0.25}
    texts = list(slants)
    words = [RawWord(t, 100 + 150 * k, 100, 230 + 150 * k, 140, 95) for k, t in enumerate(texts)]
    by_x = {w.x0: w.text for w in words}
    line = Line(words=words, bbox=(100, 100, 1100, 140))
    plain = [
        Line(words=[RawWord("recto", 100, 200 + 60 * k, 230, 240 + 60 * k, 95)], bbox=(100, 0, 1050, 1))
        for k in range(3)
    ]

    def fake(_b, bb):
        if bb == line.bbox:
            return 0.25
        if bb[2] - bb[0] > 900:
            return 0.0  # líneas rectas de la página
        return slants.get(by_x.get(bb[0]), 0.0)

    monkeypatch.setattr(L, "_line_slant", fake)
    L.mark_italic([line, *plain], np.zeros((10, 10), np.uint8))
    got = {w.text: w.italic for w in words}
    assert got["Night"] and got["Near,"] and got["Imperial"]
    assert not got["de"] and not got["Anthony"] and not got["Shadid;"]


def test_style_gate_drops_weakest_evidence_first():
    """Con más tramos que el umbral se quitan los de menor evidencia, no los
    últimos de la página (las cursivas reales del final de p7 se perdían)."""
    from bookrebuilder.core.config import JobConfig
    from bookrebuilder.core.model import Block, PageLayout
    from bookrebuilder.core.quality import repair_output_gates

    lines = []
    for k in range(6):
        strong = k >= 3  # los tramos fuertes están al FINAL de la página
        w = RawWord(f"titulo{k}", 100, 100 + 60 * k, 300, 140 + 60 * k, 95, italic=True, slant=0.3 if strong else 0.11)
        lines.append(Line(words=[w, RawWord("texto", 320, 100 + 60 * k, 500, 140 + 60 * k, 95)], bbox=(100, 0, 500, 1)))
    layout = PageLayout(blocks=[Block(lines=lines, bbox=(0, 0, 1, 1))], img_w=1000, img_h=2000)
    from pathlib import Path

    cfg = JobConfig(input_path=Path("x.pdf"))
    cfg.out_max_styled_words = 3
    repair_output_gates(layout, cfg)
    kept = [ln.words[0].italic for ln in lines]
    assert kept == [False, False, False, True, True, True]
