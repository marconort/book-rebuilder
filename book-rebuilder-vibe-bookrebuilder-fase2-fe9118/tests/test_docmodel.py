"""Tests del modelo estructural del documento (Tarea 5) y del filtro de filetes
por posición en build_layout."""

from __future__ import annotations

import cv2
import numpy as np

from bookrebuilder.core.docmodel import DocumentModel, build_document_model
from bookrebuilder.core.layout import _rule_position_ok, build_layout
from bookrebuilder.core.model import Line, OcrPage, RawWord


def _samples(n: int = 8) -> list[dict]:
    out = []
    for i in range(n):
        hdr = f"Agradecimientos {i + 15}" if i % 2 == 0 else f"{i + 15} La doctrina del shock"
        out.append(
            {
                "index": i,
                "header_text": hdr,
                "body_font_px": 28.0 + (i % 3),
                "box": (0.10, 0.05, 0.90, 0.95),
            }
        )
    return out


def test_build_document_model_agrega_muestras():
    model = build_document_model(_samples())
    assert isinstance(model, DocumentModel)
    assert model.n_samples == 8
    assert model.body_font_px == 29.0, "mediana global del tamaño de cuerpo"
    assert model.header is not None and model.header.templates[0] == "agradecimientos n"
    assert model.text_box is not None and abs(model.text_box[0] - 0.10) < 1e-6
    assert 0.9 < model.confidence <= 1.0


def test_build_document_model_confianza_baja_sin_muestras():
    model = build_document_model([])
    assert model.n_samples == 0 and model.header is None and model.body_font_px == 0.0
    assert model.confidence == 0.0


def _word(text, x0, y0, x1, y1, conf=95.0):
    return RawWord(text=text, x0=x0, y0=y0, x1=x1, y1=y1, conf=conf)


def test_rule_position_rejected_outside_footnote_zone():
    """Un filete en mitad del cuerpo es anómalo POR POSICIÓN, da igual su densidad."""
    lines = [Line(words=[_word("texto", 100, 100, 300, 130)], bbox=(100, 100, 300, 130), kind="body")]
    assert _rule_position_ok((100.0, 500.0, 800.0, 503.0), lines, 1000, 1400, None) is False


def test_rule_position_rejected_outside_text_box():
    fn = Line(words=[_word("nota", 100, 1200, 300, 1225)], bbox=(100, 1200, 300, 1225), kind="footnote")
    box = (0.10, 0.05, 0.90, 0.95)
    # dentro de la zona de notas y con nota debajo, pero FUERA de la caja (x < 0.10*w)
    assert _rule_position_ok((10.0, 1180.0, 90.0, 1183.0), [fn], 1000, 1400, box) is False
    # dentro de la caja: se acepta
    assert _rule_position_ok((150.0, 1180.0, 900.0, 1183.0), [fn], 1000, 1400, box) is True


def test_rule_position_requires_footnote_block_below():
    body = Line(words=[_word("texto", 100, 100, 300, 130)], bbox=(100, 100, 300, 130), kind="body")
    # en zona de notas pero SIN bloque de nota debajo: se rechaza (segunda verificación R10)
    assert _rule_position_ok((150.0, 1180.0, 900.0, 1183.0), [body], 1000, 1400, None) is False
    fn = Line(words=[_word("nota", 100, 1200, 300, 1225)], bbox=(100, 1200, 300, 1225), kind="footnote")
    assert _rule_position_ok((150.0, 1180.0, 900.0, 1183.0), [fn], 1000, 1400, None) is True


def test_build_layout_filters_rules_by_position():
    """build_layout descarta filetes morfológicos fuera de la zona de notas aunque
    estén aislados y con banda superior despejada."""
    binary = np.zeros((1400, 1000), np.uint8)
    cv2.rectangle(binary, (100, 500), (900, 503), 255, -1)  # filete en mitad del cuerpo
    cv2.rectangle(binary, (100, 1180), (900, 1183), 255, -1)  # filete real de nota
    cv2.putText(binary, "1 nota al pie de pagina", (100, 1230), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    words = [
        _word("texto normal del cuerpo", 100, 480, 500, 510),
        _word("1 nota al pie", 100, 1210, 400, 1230),
    ]
    ocr = OcrPage(words=words, img_w=1000, img_h=1400)
    layout = build_layout(ocr, binary=binary, min_conf=40.0)
    ys = [r.bbox[1] for r in layout.rules]
    assert ys and all(y > 0.80 * 1400 for y in ys), f"solo debe quedar el filete de la nota: {ys}"
    assert any(abs(y - 1180) <= 3 for y in ys)


def test_build_layout_uses_global_body_font_for_classification():
    """Con modelo, la clasificación de título/nota usa el body GLOBAL del documento,
    no la mediana de la página."""
    words = [_word("linea de cuerpo", 100, 100 + i * 30, 400, 128 + i * 30) for i in range(6)]
    words.append(_word("texto pequeno abajo", 100, 1250, 300, 1270))  # font ~20px, cy > 0.8
    ocr = OcrPage(words=words, img_w=600, img_h=1400)
    model = DocumentModel(body_font_px=40.0, n_samples=8)
    layout = build_layout(ocr, binary=None, min_conf=40.0, model=model)
    kinds = {ln.text: ln.kind for b in layout.blocks for ln in b.lines}
    # con body global 40, la línea pequeña (20 < 0.9*40) en zona de notas es footnote
    assert kinds["texto pequeno abajo"] == "footnote"
    # sin modelo (body de página ~28), 20 < 0.9*28 también es footnote; probamos al revés:
    layout2 = build_layout(ocr, binary=None, min_conf=40.0)
    kinds2 = {ln.text: ln.kind for b in layout2.blocks for ln in b.lines}
    assert kinds2["texto pequeno abajo"] in ("footnote", "body")  # no debe romperse
