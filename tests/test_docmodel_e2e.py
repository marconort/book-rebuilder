"""E2E de la pre-pasada del modelo de documento (Tarea 5): con >= 4 páginas
seleccionadas se muestrea el documento (OCR reutilizado vía pending), se
construye DocumentModel y las cabeceras/folios se validan por plantilla."""

from __future__ import annotations

import pymupdf

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.pipeline import run_job
from tests.conftest import make_text_pdf, scanify


def _pages(n: int = 6):
    pages = []
    for i in range(1, n + 1):
        lines = [(f"Cabecera {i}", 72.0, 50.0, 11.0, True)]
        y = 120.0
        for j in range(12):
            lines.append((f"Linea de texto del cuerpo numero {j} de la pagina {i}", 72.0, y, 11.0, False))
            y += 22.0
        lines.append((str(i), 290.0, 800.0, 10.0, False))
        pages.append(lines)
    return pages


def test_document_model_built_and_all_pages_rebuilt(tmp_path):
    text_pdf = tmp_path / "original.pdf"
    scan_pdf = tmp_path / "escaneado.pdf"
    out_pdf = tmp_path / "salida.pdf"
    make_text_pdf(text_pdf, _pages(6))
    scanify(text_pdf, scan_pdf)
    cfg = JobConfig(input_path=scan_pdf, output_path=out_pdf, engine="auto", workers=2, overwrite=True)
    rep = run_job(cfg)
    assert rep.pages_image_fallback == 0, (
        f"ninguna página debe caer a imagen: {[r.notes for r in rep.page_results if r.action == 'image_fallback']}"
    )
    assert rep.pages_rebuilt == 6
    with pymupdf.open(out_pdf) as doc:
        assert doc.page_count == 6
        for i, page in enumerate(doc):
            assert abs(page.rect.width - 595.0) < 0.5
            words = page.get_text("words")
            assert len(words) > 20, f"p{i + 1} sin texto reconstruido"
            # cabecera coherente con la plantilla y el folio = índice + offset
            hdrs = [
                " ".join(s["text"] for s in ln["spans"]).strip()
                for b in page.get_text("dict")["blocks"]
                if b["type"] == 0
                for ln in b["lines"]
                if ln["bbox"][1] < 120
            ]
            assert any("cabecera" in h.lower() and str(i + 1) in h for h in hdrs), (
                f"p{i + 1} cabecera incorrecta: {hdrs}"
            )
