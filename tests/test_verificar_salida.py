"""Test de integración del fixture de regresión (Apéndice B, verificar_salida.py v2).

Semáforo: falla contra una reconstrucción mala y pasa contra una buena.
Aquí se prueba con material sintético: un PDF de texto (actúa como la capa de
referencia tipo ocrmypdf) y la salida del pipeline sobre su versión escaneada.

En una máquina con tesseract, el fixture real es:
    ocrmypdf -l spa --skip-text naomi-extracto.pdf ref_ocrmypdf_spa.pdf   # capa de referencia
    python3 tests/verificar_salida.py ref_ocrmypdf_spa.pdf naomi-prueba5.pdf
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import make_text_pdf, scanify  # noqa: E402
from verificar_salida import main as verificar_main  # noqa: E402

from bookrebuilder.core.config import JobConfig  # noqa: E402
from bookrebuilder.core.ocr import engine_available  # noqa: E402
from bookrebuilder.core.pipeline import run_job  # noqa: E402

pytestmark = pytest.mark.skipif(
    not (engine_available("tesseract") or engine_available("rapidocr")),
    reason="no hay motor OCR disponible",
)


def test_verificar_salida_pasa_contra_reconstruccion_sana(tmp_path, capsys):
    pages = [
        [
            ("Capitulo primero", 180.0, 80.0, 20.0, True),
            ("En un lugar de la Mancha", 72.0, 140.0, 11.0, False),
            ("de cuyo nombre no quiero acordarme", 72.0, 160.0, 11.0, False),
            ("no ha mucho tiempo que vivia un hidalgo", 72.0, 180.0, 11.0, False),
            ("1", 290.0, 800.0, 10.0, False),
        ],
        [
            ("Segunda pagina del relato", 72.0, 140.0, 11.0, False),
            ("El texto continua con mas aventuras", 72.0, 170.0, 11.0, False),
            ("del hidalgo famoso y sus andanzas.", 72.0, 200.0, 11.0, False),
            ("2", 290.0, 800.0, 10.0, False),
        ],
    ]
    ref_pdf = tmp_path / "ref.pdf"
    scan_pdf = tmp_path / "scan.pdf"
    out_pdf = tmp_path / "out.pdf"
    make_text_pdf(ref_pdf, pages)
    scanify(ref_pdf, scan_pdf)
    cfg = JobConfig(input_path=scan_pdf, output_path=out_pdf, engine="auto", overwrite=True, workers=2)
    run_job(cfg)
    rc = verificar_main(str(ref_pdf), str(out_pdf))
    out = capsys.readouterr().out
    print(out)
    assert rc == 0, f"verificar_salida falló:\n{out}"
