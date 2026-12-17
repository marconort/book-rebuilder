"""Motor OCR ocrmypdf: se prueba con un binario falso que añade una capa de
texto invisible al PDF temporal (igual que haría ocrmypdf), verificando el
envoltorio imagen->PDF->capa y el mapeo de coordenadas pt->px."""

from __future__ import annotations

import os

import numpy as np
import pytest

from bookrebuilder.core.ocr import engine_available, get_engine
from bookrebuilder.core.ocr.ocrmypdf_engine import OcrMyPdfEngine

FAKE = """#!/usr/bin/env python3
import sys
import pymupdf

paths = [a for a in sys.argv[1:] if a.endswith(".pdf")]
inp, outp = paths[-2], paths[-1]
doc = pymupdf.open(inp)
for page in doc:
    page.insert_text(
        (10.0, 20.0),
        "MandelaZZQ capa ocrmypdf de prueba con diez palabras o mas aqui",
        render_mode=3,
    )
doc.save(outp)
"""


@pytest.fixture()
def fake_ocrmypdf(tmp_path, monkeypatch):
    fake = tmp_path / "ocrmypdf"
    fake.write_text(FAKE)
    fake.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    return fake


def test_ocrmypdf_engine_extrae_capa_con_coordenadas(fake_ocrmypdf):
    eng = OcrMyPdfEngine(ocrmypdf_cmd=str(fake_ocrmypdf))
    img = np.full((3000, 2400, 3), 255, np.uint8)
    ocr = eng.run(img, "spa")
    assert ocr.engine == "ocrmypdf"
    assert ocr.img_w == 2400 and ocr.img_h == 3000
    texts = [w.text for w in ocr.words]
    assert "MandelaZZQ" in texts and len(texts) >= 10
    w0 = next(w for w in ocr.words if w.text == "MandelaZZQ")
    # la capa está en pt a 300 dpi: px = pt * 300/72
    assert abs(w0.x0 - 10.0 * 300 / 72) < 1.5
    # y0 de words es el borde superior del glifo; la baseline (20 pt) cae dentro del bbox
    assert w0.y0 < 20.0 * 300 / 72 < w0.y1


def test_engine_disponible_y_get_engine(fake_ocrmypdf):
    assert engine_available("ocrmypdf")
    eng = get_engine("ocrmypdf")
    assert eng.name == "ocrmypdf"


def test_get_engine_ocrmypdf_sin_binario_lanza_error_claro(monkeypatch, tmp_path):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert not engine_available("ocrmypdf")
    with pytest.raises(ValueError, match="ocrmypdf"):
        get_engine("ocrmypdf")
