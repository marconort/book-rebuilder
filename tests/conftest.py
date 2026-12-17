"""Utilidades de test: genera PDF "escaneados" sintéticos a partir de PDF de texto."""

from __future__ import annotations

import cv2
import numpy as np
import pymupdf
import pytest

A4 = (595.0, 842.0)

SAMPLE_PAGES: list[list[tuple[str, float, float, float, bool]]] = [
    [
        ("Capítulo primero", 180.0, 120.0, 22.0, True),
        ("En un lugar de la Mancha", 72.0, 200.0, 11.0, False),
        ("de cuyo nombre no quiero acordarme, no ha mucho", 72.0, 220.0, 11.0, False),
        ("tiempo que vivía un hidalgo de los de lanza en", 72.0, 240.0, 11.0, False),
        ("astillero, adarga antigua, rocín flaco y galgo", 72.0, 260.0, 11.0, False),
        ("corredor.", 72.0, 280.0, 11.0, False),
        ("1", 290.0, 800.0, 10.0, False),
    ],
    [
        ("Segunda página del relato", 72.0, 100.0, 11.0, False),
        ("El texto continúa aquí con más aventuras del", 72.0, 130.0, 11.0, False),
        ("hidalgo famoso, narradas con todo detalle y", 72.0, 150.0, 11.0, False),
        ("prolijidad por el autor original.", 72.0, 170.0, 11.0, False),
        ("2", 290.0, 800.0, 10.0, False),
    ],
    [],
]


def make_text_pdf(path, pages=SAMPLE_PAGES, size=A4) -> None:
    """Crea un PDF born-digital con líneas de texto en posiciones conocidas."""
    doc = pymupdf.open()
    for lines in pages:
        page = doc.new_page(width=size[0], height=size[1])
        for text, x, y, fs, bold in lines:
            page.insert_text((x, y), text, fontname="tibo" if bold else "tiro", fontsize=fs)
    doc.save(str(path))
    doc.close()


def scanify(
    src_pdf,
    dst_pdf,
    dpi: int = 300,
    tint=(255, 240, 200),
    noise: float = 5.0,
    jpeg_quality: int = 85,
    noise_only_page: int | None = None,
) -> None:
    """Convierte un PDF de texto en un PDF "escaneado": cada página es una imagen JPEG
    amarillenta y con ruido. Si ``noise_only_page`` es un índice, esa página recibe
    solo ruido (sin texto), para probar el fallback a imagen."""
    src = pymupdf.open(src_pdf)
    out = pymupdf.open()
    rng = np.random.default_rng(42)
    for i, page in enumerate(src):
        w_pt, h_pt = page.rect.width, page.rect.height
        if noise_only_page is not None and i == noise_only_page:
            h_px, w_px = int(h_pt * dpi / 72), int(w_pt * dpi / 72)
            arr = np.full((h_px, w_px, 3), 190, np.float32)
            arr += rng.normal(0, 45, arr.shape)
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        else:
            pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB)
            arr = (
                np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3].astype(np.float32)
            )
            factor = np.array([tint[0] / 255.0, tint[1] / 255.0, tint[2] / 255.0], np.float32)
            arr = arr * factor + rng.normal(0, noise, arr.shape)
            arr = np.clip(arr, 0, 255).astype(np.uint8)
        bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
        ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality])
        assert ok
        npage = out.new_page(width=w_pt, height=h_pt)
        npage.insert_image(npage.rect, stream=buf.tobytes())
    out.save(str(dst_pdf))
    out.close()
    src.close()


@pytest.fixture
def scanned_pdf(tmp_path):
    """PDF escaneado sintético de 3 páginas (la 3.ª solo tiene ruido)."""
    text_pdf = tmp_path / "original.pdf"
    scan_pdf = tmp_path / "escaneado.pdf"
    pages = [list(p) for p in SAMPLE_PAGES]
    make_text_pdf(text_pdf, pages)
    scanify(text_pdf, scan_pdf, noise_only_page=2)
    return scan_pdf, text_pdf
