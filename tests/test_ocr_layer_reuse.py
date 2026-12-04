"""Reutilización de la capa OCR invisible existente (p. ej. ocrmypdf).

Si la página de entrada ya trae una capa OCR con coordenadas (render mode 3),
el motor la reutiliza como OcrPage en vez de re-OCRear la imagen: el texto es el
de la capa (p. ej. 'Mandela', no un 'Mandcla' del re-OCR) y se ahorra el OCR.
Modos: auto (>= 30 palabras), always (>= 10), never (siempre re-OCR)."""

from __future__ import annotations

import numpy as np
import pymupdf
import pytest

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.pdf_analyzer import ocr_from_pdf_layer
from bookrebuilder.core.pipeline import run_job
from bookrebuilder.core.renderer import PageImage
from tests.conftest import make_text_pdf, scanify

LAYER_TEXT = (
    "MandelaZZQ y otros nombres propios del relato reconstruido aqui sin reocr "
    "porque la capa existente ya es fiable y tiene coordenadas exactas de cada "
    "palabra del documento escaneado con anterioridad por otra herramienta de ocr"
)


def _add_invisible_layer(src_pdf, dst_pdf, text: str = LAYER_TEXT) -> None:
    src = pymupdf.open(src_pdf)
    out = pymupdf.open()
    out.insert_pdf(src)
    src.close()
    words = text.split()
    for page in out:
        y = 100.0
        for i in range(0, len(words), 8):
            page.insert_text((72.0, y), " ".join(words[i : i + 8]), render_mode=3)
            y += 16.0
    out.save(str(dst_pdf))
    out.close()


@pytest.fixture()
def layered_scan(tmp_path):
    text_pdf = tmp_path / "original.pdf"
    scan_pdf = tmp_path / "escaneo.pdf"
    layered = tmp_path / "escaneo-con-capa.pdf"
    make_text_pdf(text_pdf)
    scanify(text_pdf, scan_pdf)
    _add_invisible_layer(scan_pdf, layered)
    return layered


def _run(layered, tmp_path, name, reuse):
    out_pdf = tmp_path / name
    cfg = JobConfig(
        input_path=layered,
        output_path=out_pdf,
        engine="auto",
        workers=1,
        overwrite=True,
        reuse_ocr_layer=reuse,
    )
    rep = run_job(cfg)
    with pymupdf.open(out_pdf) as doc:
        text = "\n".join(doc[i].get_text() for i in range(doc.page_count))
    return rep, text


def test_auto_reuses_dense_layer(layered_scan, tmp_path):
    rep, text = _run(layered_scan, tmp_path, "out-auto.pdf", "auto")
    assert rep.pages_image_fallback == 0
    assert "MandelaZZQ" in text


def test_never_reocrs_image(layered_scan, tmp_path):
    _, text = _run(layered_scan, tmp_path, "out-never.pdf", "never")
    assert "MandelaZZQ" not in text


def test_always_reuses_sparse_layer(tmp_path):
    text_pdf = tmp_path / "original.pdf"
    scan_pdf = tmp_path / "escaneo.pdf"
    layered = tmp_path / "capa-rala.pdf"
    make_text_pdf(text_pdf)
    scanify(text_pdf, scan_pdf)
    _add_invisible_layer(scan_pdf, layered, "MandelaZZQ nombre propio del relato reconstruido aqui ya hoy ahora")
    _, text = _run(layered, tmp_path, "out-always.pdf", "always")
    assert "MandelaZZQ" in text


def test_ocr_from_pdf_layer_coordinates():
    doc = pymupdf.open()
    page = doc.new_page(width=400.0, height=336.0)
    page.insert_text((24.0, 48.0), "hola mundo cruel extra", render_mode=3, fontsize=9)
    page.insert_text((24.0, 64.0), "uno dos tres cuatro cinco seis siete", render_mode=3, fontsize=9)
    work = PageImage(
        img=np.full((1400, 1000, 3), 255, np.uint8), sx=0.24, sy=0.24, ox=0.0, oy=0.0, dpi=300.0, source="t"
    )
    ocr = ocr_from_pdf_layer(page, work)
    assert ocr is not None and ocr.engine == "pdf-layer"
    assert ocr.img_w == 1000 and ocr.img_h == 1400
    assert all(w.conf == 100.0 for w in ocr.words)
    ref = {w[4]: w for w in page.get_text("words")}
    hola = next(w for w in ocr.words if w.text == "hola")
    assert abs(hola.x0 - ref["hola"][0] / 0.24) < 0.6
    assert abs(hola.y0 - ref["hola"][1] / 0.24) < 0.6


def test_layer_quality_gate_rejects_garbage_layer(tmp_path):
    """Una capa existente deficiente (basura OCR) no se reutiliza: se re-OCRea."""
    from bookrebuilder.core.pdf_analyzer import layer_quality

    mk = lambda toks: [  # noqa: E731
        __import__("bookrebuilder.core.model", fromlist=["RawWord"]).RawWord(
            text=t, x0=0, y0=0, x1=10, y1=10, conf=100.0
        )
        for t in toks
    ]
    assert layer_quality(mk(["la", "vida", "es", "bella", "y", "todo", "marcha", "bien", "hoy"])) == 1.0
    assert layer_quality(mk(["~", "__", "::", "==", "^^", "||", "..", "~~"] * 5)) == 0.0

    text_pdf = tmp_path / "original.pdf"
    scan_pdf = tmp_path / "escaneo.pdf"
    layered = tmp_path / "capa-basura.pdf"
    make_text_pdf(text_pdf)
    scanify(text_pdf, scan_pdf)
    _add_invisible_layer(scan_pdf, layered, "~ __ :: == ^^ || .. ~~ == ^^ || .. ~~ :: __" * 3)
    out_pdf = tmp_path / "out.pdf"
    cfg = JobConfig(input_path=layered, output_path=out_pdf, engine="auto", workers=1, overwrite=True)
    rep = run_job(cfg)
    with pymupdf.open(out_pdf) as doc:
        text = "\n".join(doc[i].get_text() for i in range(doc.page_count))
    assert rep.pages_image_fallback == 0
    assert "MandelaZZQ" not in text
    assert "__" not in text and "Cap" in text or "capitulo" in text.lower() or len(text) > 50


def test_font_metric_samples_body_words_with_reused_layer(tmp_path):
    """R4b: con capa OCR reutilizada el selector veía '0/2 palabras medibles' (las
    cajas de la capa no son de tinta). Ahora las palabras se re-miden sobre la
    imagen: >= 40 palabras, fuente con puntuación en el informe y tamaño medido."""
    import re

    body = "En un lugar de la Mancha de cuyo nombre no quiero acordarme vivia un hidalgo"
    lines = [(body, 72.0, 120.0 + 18 * k, 11.0, False) for k in range(16)]
    text_pdf = tmp_path / "t.pdf"
    scan_pdf = tmp_path / "s.pdf"
    layered = tmp_path / "l.pdf"
    make_text_pdf(text_pdf, [lines, lines])
    scanify(text_pdf, scan_pdf)
    src = pymupdf.open(scan_pdf)
    out = pymupdf.open()
    out.insert_pdf(src)
    for page in out:
        for text, x, y, _, _ in lines:
            # capa como la de ocrmypdf: mismo texto, posición y ancho de palabra,
            # glifos invisibles; la altura de sus cajas es la de la fuente
            # (ascendente-descendente), no la de la tinta
            page.insert_text((x, y), text, render_mode=3, fontsize=11.0, fontname="tiro")
    out.save(str(layered))
    rep = run_job(JobConfig(input_path=layered, output_path=tmp_path / "o.pdf", workers=1, overwrite=True))
    notes = " ".join(rep.font_notes)
    m = re.search(r"sobre (\d+) palabras", notes)
    assert m and int(m.group(1)) >= 40, notes
    size = re.search(r"tamaño de cuerpo medido por métrica: ([\d.]+) pt", notes)
    assert size and abs(float(size.group(1)) / 11.0 - 1) < 0.05, notes
    assert any("pdf-layer" in n for r in rep.page_results for n in r.notes)


def test_layer_note_matches_what_was_done():
    """Cosmético (prueba 15, p1): la nota no puede decir 'reconstruida como texto
    vectorial' en una portada conservada como imagen."""
    from bookrebuilder.core.model import OcrPage
    from bookrebuilder.core.pipeline import _layer_note

    img = PageImage(img=None, sx=1, sy=1)
    ocr = OcrPage(words=[], img_w=1, img_h=1, engine="tesseract")
    assert "conserva como imagen" in _layer_note(ocr, img, "image_fallback")
    assert "texto vectorial" not in _layer_note(ocr, img, "image_fallback")
    layer = OcrPage(words=[], img_w=1, img_h=1, engine="pdf-layer")
    assert "reutilizada" in _layer_note(layer, img, "rebuilt")
    img.leaders = [object()]
    assert "índice" in _layer_note(ocr, img, "rebuilt")
