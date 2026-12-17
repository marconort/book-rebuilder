"""Modo solo-capa-ocr (--solo-capa-ocr): conserva la capa OCR invisible y elimina
la imagen de escaneo; portadas/arte y páginas sin capa fiable quedan como imagen;
las ilustraciones se conservan como recortes en su posición original."""

from __future__ import annotations

import pymupdf
import pytest

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.strip import run_strip_job

DPI = 150
W, H = 595.0, 842.0


def _scan_page(doc, lines, figure=False, garbage_layer=False):
    """Página 'escaneada': imagen de fondo + capa OCR invisible con las palabras."""
    tmp = pymupdf.open()
    tp = tmp.new_page(width=W, height=H)
    y = 80.0
    for ln in lines:
        tp.insert_text((72, y), ln, fontname="tiro", fontsize=11)
        y += 18
    if figure:
        r = pymupdf.Rect(200, 300, 420, 460)
        tp.draw_rect(r, color=(0, 0, 0), width=4)
        for k in range(6):
            tp.draw_line(
                pymupdf.Point(r.x0 + 10, r.y0 + 20 + k * 22), pymupdf.Point(r.x1 - 10, r.y0 + 40 + k * 22), width=2
            )
    pix = tp.get_pixmap(dpi=DPI)
    page = doc.new_page(width=W, height=H)
    page.insert_image(page.rect, pixmap=pix)
    if garbage_layer:
        for i in range(40):
            page.insert_text((72 + i * 8, 700), "~", fontsize=11, render_mode=3)
    else:
        # capa invisible por línea completa (los espacios del texto separan palabras
        # en la extracción, a diferencia de insertos palabra a palabra sueltos)
        yy = 80.0
        for ln in lines:
            page.insert_text((72, yy), ln, fontname="tiro", fontsize=11, render_mode=3)
            yy += 18
    return page


def _body_lines(n=30):
    return [f"linea numero {i} del parrafo de prueba con varias palabras de relleno aqui" for i in range(n)]


@pytest.fixture()
def scan_pdf(tmp_path):
    doc = pymupdf.open()
    _scan_page(doc, ["PORTADA DEL LIBRO DE PRUEBA"], figure=False)  # p1: portada (poco texto, imagen pleine)
    # portada real: mucho arte oscuro -> draw a big dark rect on p1 image? p1 has little text + full image
    _scan_page(doc, _body_lines(35))  # p2: texto con capa buena
    _scan_page(doc, _body_lines(35), figure=True)  # p3: texto + ilustración
    _scan_page(doc, _body_lines(35), garbage_layer=True)  # p4: capa basura
    p = tmp_path / "scan.pdf"
    doc.save(str(p))
    return p


def _fullpage_images(page):
    imgs = page.get_images(full=True)
    return sum(
        1
        for im in imgs
        for r in page.get_image_rects(im[0])
        if r.width > 0.9 * page.rect.width and r.height > 0.9 * page.rect.height
    )


def test_solo_capa_ocr_estructura(scan_pdf, tmp_path):
    out_pdf = tmp_path / "out.pdf"
    cfg = JobConfig(input_path=scan_pdf, output_path=out_pdf, workers=1, overwrite=True, strip_ocr_layer=True)
    rep = run_strip_job(cfg)
    assert out_pdf.exists()
    assert rep.pages_total == 4
    actions = {r.index: r.action for r in rep.page_results}
    assert actions[1] == "solo_capa" and actions[2] == "solo_capa"
    assert actions[3] == "imagen_sin_capa", "capa basura -> imagen (re-OCR no aplica en este modo)"

    doc = pymupdf.open(out_pdf)
    assert doc.page_count == 4
    for i in range(4):
        assert abs(doc[i].rect.width - W) < 0.5 and abs(doc[i].rect.height - H) < 0.5

    # p2: sin imagen de página, texto OCR presente Y VISIBLE (píxeles negros al renderizar)
    p2 = doc[1]
    assert _fullpage_images(p2) == 0
    words = p2.get_text("words")
    assert len(words) >= 30 and any(w[4] == "parrafo" for w in words)
    import numpy as np

    pix = p2.get_pixmap(dpi=100, colorspace=pymupdf.csGRAY)
    arr = np.frombuffer(pix.samples, np.uint8)
    assert (arr < 128).mean() > 0.005, "el texto debe ser visible (render_mode=0), no invisible"

    # p3: ilustración como recorte (imagen pequeña) + texto
    p3 = doc[2]
    assert _fullpage_images(p3) == 0
    small = [
        r
        for im in p3.get_images(full=True)
        for r in p3.get_image_rects(im[0])
        if r.width < 0.9 * p3.rect.width and r.width > 30
    ]
    assert small, "la ilustración debe conservarse como recorte de imagen"
    assert any(w[4] == "linea" for w in p3.get_text("words"))

    # p4: capa basura -> imagen de página completa conservada
    assert _fullpage_images(doc[3]) == 1

    # p1 (portada con poca tinta oscura y poco texto): o bien imagen (arte) o solo_capa; no debe romperse
    assert doc[0].rect.width == W

    # reducción de peso
    assert rep.dst_bytes < rep.src_bytes
    assert rep.reduction_pct > 0


def test_solo_capa_ocr_portada_arte_como_imagen(tmp_path):
    """Portada con arte oscuro denso (dark_ink >= 0,15) -> imagen, no solo_capa."""
    doc = pymupdf.open()
    tmp = pymupdf.open()
    tp = tmp.new_page(width=W, height=H)
    tp.draw_rect(pymupdf.Rect(0, 0, W, H), fill=(0.2, 0.2, 0.25), color=None)
    tp.insert_text((72, 400), "TITULO", fontname="tiro", fontsize=40)
    pix = tp.get_pixmap(dpi=DPI)
    page = doc.new_page(width=W, height=H)
    page.insert_image(page.rect, pixmap=pix)
    for w in tmp[0].get_text("words"):
        page.insert_text((w[0], w[3]), w[4], fontsize=40, render_mode=3)
    _scan_page(doc, _body_lines(35))
    src = tmp_path / "libro.pdf"
    doc.save(str(src))
    out_pdf = tmp_path / "out.pdf"
    cfg = JobConfig(input_path=src, output_path=out_pdf, workers=1, overwrite=True, strip_ocr_layer=True)
    rep = run_strip_job(cfg)
    actions = {r.index: r.action for r in rep.page_results}
    assert actions[0] == "imagen_arte", f"portada de arte como imagen: {actions}"
    assert actions[1] == "solo_capa"
    od = pymupdf.open(out_pdf)
    assert _fullpage_images(od[0]) == 1
    assert _fullpage_images(od[1]) == 0


def test_solo_capa_ocr_original_no_modificado(scan_pdf, tmp_path):
    before = scan_pdf.read_bytes()
    out_pdf = tmp_path / "out.pdf"
    cfg = JobConfig(input_path=scan_pdf, output_path=out_pdf, workers=1, overwrite=True, strip_ocr_layer=True)
    run_strip_job(cfg)
    assert scan_pdf.read_bytes() == before
