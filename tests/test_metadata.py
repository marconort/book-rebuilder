"""Metadatos del ejemplar en el PDF de salida (R-META).

Regla de mezcla: lo aportado por el usuario manda; lo que no aporta se hereda
del original; nada se inventa. El informe anota qué metadatos se aplicaron.
"""

from __future__ import annotations

import pymupdf
import pytest

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.ocr import engine_available
from bookrebuilder.core.pipeline import run_job

pytestmark = pytest.mark.skipif(
    not (engine_available("tesseract") or engine_available("rapidocr")),
    reason="no hay motor OCR disponible en este entorno",
)


def _scan_with_metadata(tmp_path, meta: dict) -> object:
    from tests.conftest import make_text_pdf, scanify

    text = tmp_path / "t.pdf"
    scan = tmp_path / "s.pdf"
    body = "texto del cuerpo del libro para reconstruir con metadatos del ejemplar"
    lines = [(body, 72.0, 120.0 + 18 * k, 11.0, False) for k in range(8)]
    make_text_pdf(text, [lines])
    scanify(text, scan)
    doc = pymupdf.open(scan)
    m = {k: v for k, v in doc.metadata.items() if v}
    m.update({k: v for k, v in meta.items() if v})
    doc.close()
    d = pymupdf.open(scan)
    d.set_metadata(m)
    d.saveIncr()
    d.close()
    return scan


def test_user_metadata_wins_and_missing_is_inherited(tmp_path):
    scan = _scan_with_metadata(tmp_path, {"title": "Título del escaneo", "producer": "Escáner X"})
    out = tmp_path / "o.pdf"
    cfg = JobConfig(
        input_path=scan,
        output_path=out,
        workers=2,
        overwrite=True,
        meta_title="La doctrina del shock",
        meta_author="Naomi Klein",
        meta_subject="Paidós, 2007",
        meta_keywords="Naomi Klein, Paidós, 2007, economía",
    )
    report = run_job(cfg)
    with pymupdf.open(out) as d:
        m = d.metadata
    assert m["title"] == "La doctrina del shock", "el título del usuario manda"
    assert m["author"] == "Naomi Klein"
    assert "Paidós, 2007" in m["subject"]
    assert "economía" in m["keywords"]
    assert m["producer"] == "Escáner X", "el campo no aportado se hereda del original"
    assert any("título" in n and "autor" in n for n in report.meta_notes), report.meta_notes


def test_no_metadata_fields_leaves_original_untouched(tmp_path):
    scan = _scan_with_metadata(tmp_path, {"title": "Título del escaneo"})
    out = tmp_path / "o.pdf"
    run_job(JobConfig(input_path=scan, output_path=out, workers=2, overwrite=True))
    with pymupdf.open(out) as d:
        assert d.metadata["title"] == "Título del escaneo", "sin datos del usuario se conserva el original"
    with pymupdf.open(scan) as s:
        assert s.metadata["title"] == "Título del escaneo", "el original nunca se modifica"
