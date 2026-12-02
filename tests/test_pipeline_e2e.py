"""Test end-to-end: PDF escaneado sintético -> PDF reconstruido con texto vectorial.

Usa el primer motor OCR disponible (tesseract o rapidocr).
"""

from __future__ import annotations

import hashlib

import pymupdf
import pytest

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.ocr import engine_available
from bookrebuilder.core.pipeline import run_job

pytestmark = pytest.mark.skipif(
    not (engine_available("tesseract") or engine_available("rapidocr")),
    reason="no hay motor OCR disponible en este entorno",
)


def _sha256(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_e2e_rebuild(scanned_pdf, tmp_path):
    scan_pdf, _text_pdf = scanned_pdf
    out_pdf = tmp_path / "reconstruido.pdf"
    before = _sha256(scan_pdf)

    cfg = JobConfig(
        input_path=scan_pdf,
        output_path=out_pdf,
        language="spa",
        engine="auto",
        font="DejaVu Serif",
        mode="balanced",
        pages={1, 2, 3},
        workers=2,
        overwrite=True,
    )
    report = run_job(cfg)

    assert _sha256(scan_pdf) == before, "el archivo original no debe modificarse"
    assert out_pdf.is_file()
    assert report.pages_total == 3
    assert report.pages_rebuilt >= 1
    assert report.pages_image_fallback == 1
    assert 3 in report.review_pages

    src = pymupdf.open(scan_pdf)
    dst = pymupdf.open(out_pdf)
    assert dst.page_count == src.page_count == 3
    for i in range(3):
        assert abs(dst[i].rect.width - src[i].rect.width) < 0.01
        assert abs(dst[i].rect.height - src[i].rect.height) < 0.01

    page0_text = dst[0].get_text()
    assert "Cap" in page0_text or "apitulo" in page0_text
    words = dst[0].get_text("words")
    assert words, "la página reconstruida debe tener texto seleccionable"
    xs = [w[0] for w in words]
    assert min(xs) < 90, "el margen izquierdo original (~72 pt) debe conservarse"

    assert report.dst_bytes < report.src_bytes, "el PDF reconstruido debe ser más pequeño"
    assert report.reduction_pct > 0
    src.close()
    dst.close()


def test_e2e_pages_subset(scanned_pdf, tmp_path):
    scan_pdf, _ = scanned_pdf
    out_pdf = tmp_path / "parcial.pdf"
    cfg = JobConfig(
        input_path=scan_pdf,
        output_path=out_pdf,
        engine="auto",
        pages={2},
        overwrite=True,
    )
    report = run_job(cfg)
    assert report.pages_total == 3
    assert report.pages_rebuilt == 1
    assert report.pages_copied == 2
    with pymupdf.open(out_pdf) as dst:
        assert dst.page_count == 3
        assert "Segunda" in dst[1].get_text()
