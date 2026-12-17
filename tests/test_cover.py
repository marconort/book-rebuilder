"""D15 — portadas y páginas plenas de arte: se conservan como imagen re-optimizada.

Una portada (imagen a página completa con arte denso y poco texto sobre él) no
debe reconstruirse tipográficamente: se conserva como imagen, con las
dimensiones exactas y el peso reducido por recodificación. La página de texto
del mismo libro sí debe reconstruirse con texto vectorial.
"""

from __future__ import annotations

import cv2
import numpy as np
import pymupdf
import pytest

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.model import OcrPage, PageInfo, RawWord
from bookrebuilder.core.ocr import engine_available
from bookrebuilder.core.pipeline import run_job
from bookrebuilder.core.quality import is_full_art_page

pytestmark = pytest.mark.skipif(
    not (engine_available("tesseract") or engine_available("rapidocr")),
    reason="no hay motor OCR disponible en este entorno",
)


def _cover_image(w: int = 900, h: int = 1350) -> bytes:
    """Portada sintética: arte denso a color con un título encima."""
    rng = np.random.default_rng(7)
    arr = rng.integers(20, 90, (h, w, 3), dtype=np.uint8)
    for _ in range(40):
        x0, y0 = int(rng.integers(0, w - 200)), int(rng.integers(0, h - 80))
        cv2.rectangle(
            arr, (x0, y0), (min(w, x0 + 200), min(h, y0 + 60)), tuple(int(c) for c in rng.integers(90, 255, 3)), -1
        )
    cv2.putText(arr, "LA DOCTRINA", (100, 400), cv2.FONT_HERSHEY_DUPLEX, 2.2, (255, 255, 255), 8)
    cv2.putText(arr, "DEL SHOCK", (100, 500), cv2.FONT_HERSHEY_DUPLEX, 2.2, (255, 255, 255), 8)
    ok, buf = cv2.imencode(".jpg", arr, [cv2.IMWRITE_JPEG_QUALITY, 90])
    assert ok
    return buf.tobytes()


def _art_book_pdf(path) -> None:
    """PDF 'escaneado' de 2 páginas: portada (arte denso) + página de texto."""
    out = pymupdf.open()
    page = out.new_page(width=595, height=842)
    page.insert_image(page.rect, stream=_cover_image())
    page2 = out.new_page(width=595, height=842)
    pix = pymupdf.open()
    p = pix.new_page(width=595, height=842)
    y = 120
    for _ in range(16):
        p.insert_text((72, y), "linea de texto del cuerpo del libro para reconstruir", fontname="tiro", fontsize=11)
        y += 30
    rendered = p.get_pixmap(dpi=200)
    arr = np.frombuffer(rendered.samples, np.uint8).reshape(rendered.height, rendered.width, rendered.n)[:, :, :3]
    ok, buf = cv2.imencode(".jpg", arr[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 85])
    assert ok
    page2.insert_image(page2.rect, stream=buf.tobytes())
    out.save(str(path))
    out.close()
    pix.close()


def _info(**kw) -> PageInfo:
    base = dict(
        index=0,
        width_pt=595.0,
        height_pt=842.0,
        rotation=0,
        has_digital_text=False,
        is_blank=False,
        color_mode="color",
        image_dpi=200.0,
        image_covers_page=True,
        ink_fraction=0.35,
        dark_ink_fraction=0.35,
    )
    base.update(kw)
    return PageInfo(**base)


def test_is_full_art_page_detects_cover_and_rejects_text_page():
    cover_ocr = OcrPage(words=[RawWord("LA", 10, 10, 40, 50, 95.0)], img_w=900, img_h=1350)
    assert is_full_art_page(_info(), cover_ocr)
    text_page = OcrPage(
        words=[RawWord(f"palabra{i}", 10 + i, 10, 30 + i, 50, 95.0) for i in range(150)],
        img_w=900,
        img_h=1350,
    )
    assert not is_full_art_page(_info(dark_ink_fraction=0.04), text_page), (
        "una página de texto con tinta oscura normal debe reconstruirse"
    )
    sparse_text = OcrPage(words=[RawWord("TITULO", 10, 10, 80, 50, 95.0)], img_w=900, img_h=1350)
    assert not is_full_art_page(_info(dark_ink_fraction=0.04), sparse_text), (
        "una página de texto dispersa (papel claro, tinta de texto) debe reconstruirse como texto"
    )
    assert not is_full_art_page(_info(image_covers_page=False), cover_ocr), (
        "sin imagen a página completa no hay portada"
    )


def test_cover_page_is_kept_as_optimized_image(tmp_path):
    src = tmp_path / "con-portada.pdf"
    dst = tmp_path / "reconstruido.pdf"
    _art_book_pdf(src)
    cfg = JobConfig(
        input_path=src,
        output_path=dst,
        language="spa",
        engine="auto",
        font="Noto Serif",
        mode="balanced",
        overwrite=True,
        workers=2,
    )
    report = run_job(cfg)

    p0 = report.page_results[0]
    assert p0.action == "image_fallback", "la portada no debe reconstruirse como texto"
    assert any("portada" in n or "plena de arte" in n for n in p0.notes)
    assert report.page_results[1].action == "rebuilt"

    with pymupdf.open(src) as s, pymupdf.open(dst) as d:
        assert d.page_count == s.page_count == 2
        for i in range(2):
            assert abs(d[i].rect.width - s[i].rect.width) < 0.01
            assert abs(d[i].rect.height - s[i].rect.height) < 0.01
        assert len(d[0].get_images(full=True)) == 1, "la portada debe salir como imagen"
        assert not d[0].get_text().strip(), "la portada no debe llevar texto vectorial añadido"
        words = d[1].get_text("words")
        assert words, "la página de texto sí debe reconstruirse con texto seleccionable"
    assert report.dst_bytes < report.src_bytes, (
        "el conjunto debe pesar menos: cuerpo reconstruido + portada recodificada"
    )
