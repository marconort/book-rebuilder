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


def _add_invisible_ocr_layer(scan_pdf, dst_path):
    """Simula la capa de texto invisible de ocrmypdf (render mode 3) sobre el escaneo."""
    src = pymupdf.open(scan_pdf)
    out = pymupdf.open()
    out.insert_pdf(src)
    src.close()
    for page in out:
        page.insert_text((72.0, 120.0), "capa invisible uno", render_mode=3)
        page.insert_text((72.0, 140.0), "capa invisible dos", render_mode=3)
    out.save(str(dst_path))
    out.close()


def test_analyzer_invisible_layer_is_not_digital_text(scanned_pdf, tmp_path):
    scan_pdf, _ = scanned_pdf
    from bookrebuilder.core.pdf_analyzer import analyze_page

    with pymupdf.open(scan_pdf) as doc:
        info = analyze_page(doc, 0)
    assert not info.has_digital_text
    assert not info.has_ocr_layer

    layered = tmp_path / "con-ocrmypdf.pdf"
    _add_invisible_ocr_layer(scan_pdf, layered)
    with pymupdf.open(layered) as doc:
        info = analyze_page(doc, 0)
    assert not info.has_digital_text, "la capa invisible NO es texto digital real"
    assert info.has_ocr_layer, "debe detectarse como capa OCR de otra herramienta"

    with pymupdf.open(layered) as doc:
        doc[0].insert_text((72.0, 200.0), "texto visible", render_mode=0)
        info = analyze_page(doc, 0)
    assert info.has_digital_text, "el texto visible sí cuenta como texto digital"


def test_e2e_ocrmypdf_input_is_rebuilt(scanned_pdf, tmp_path):
    scan_pdf, _ = scanned_pdf
    layered = tmp_path / "con-ocrmypdf.pdf"
    out_pdf = tmp_path / "reconstruido.pdf"
    _add_invisible_ocr_layer(scan_pdf, layered)

    cfg = JobConfig(
        input_path=layered,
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

    assert report.pages_copied == 0, "ninguna página debe copiarse por 'ya tenía texto'"
    assert report.pages_rebuilt >= 1, "el escaneo con capa invisible debe reconstruirse"
    assert report.dst_bytes < report.src_bytes, "la reconstrucción debe reducir el peso"

    with pymupdf.open(out_pdf) as dst:
        page0_text = dst[0].get_text()
        assert "capa invisible" not in page0_text, "la capa invisible original no debe persistir"
        words = dst[0].get_text("words")
        assert words, "la página reconstruida debe tener texto seleccionable"
    notes = [n for r in report.page_results for n in r.notes if "ocrmypdf" in n]
    assert notes, "el informe debe anotar que la capa invisible fue sustituida"


def test_rebuilt_pages_have_a_single_content_stream(tmp_path, scanned_pdf):
    """Cada insert_text añadía un flujo de contenido a la página (~300 por página):
    la salida pesaba el doble sin necesidad. Ahora las páginas construidas llevan
    un único flujo y el texto extraído no cambia."""
    import pymupdf

    from bookrebuilder.core.config import JobConfig
    from bookrebuilder.core.pipeline import run_job

    scan, _ = scanned_pdf
    out = tmp_path / "o.pdf"
    rep = run_job(JobConfig(input_path=scan, output_path=out, workers=1, overwrite=True))
    with pymupdf.open(out) as doc:
        for r in rep.page_results:
            if r.action == "rebuilt":
                assert len(doc[r.index].get_contents()) == 1
                assert doc[r.index].get_text().strip()
