"""Páginas de capas (MRC, como las de Internet Archive).

Un fondo borroso sin texto y, encima, una imagen con máscara que lleva las
letras. Tomar solo la imagen mayor deja la página sin texto (salidas Vidal
«reconstruido5»: confianza 25 y páginas emborronadas). Debe renderizarse.
"""

import cv2
import numpy as np
import pymupdf

from bookrebuilder.core.renderer import render_page


def _png(arr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", arr)
    assert ok
    return buf.tobytes()


def _layered_doc() -> pymupdf.Document:
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=600)
    background = np.full((600, 400, 3), 225, np.uint8)  # fondo sin texto
    page.insert_image(page.rect, stream=_png(background))
    ink = np.zeros((600, 400, 3), np.uint8)
    mask = np.zeros((600, 400), np.uint8)
    cv2.putText(mask, "TEXTO", (60, 300), cv2.FONT_HERSHEY_SIMPLEX, 3, 255, 12)
    page.insert_image(page.rect, stream=_png(ink), mask=_png(mask))
    return doc


def test_layered_page_is_rendered_not_background_only():
    doc = _layered_doc()
    img = render_page(doc, 0, dpi=72)
    assert img.source == "rendered"
    assert img.raw_bytes is None
    gray = cv2.cvtColor(img.color(), cv2.COLOR_BGR2GRAY)
    assert (gray < 80).sum() > 2000  # las letras de la capa superior están


def test_single_scan_image_still_used_directly():
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=600)
    scan = np.full((1200, 800, 3), 240, np.uint8)
    cv2.putText(scan, "TEXTO", (100, 600), cv2.FONT_HERSHEY_SIMPLEX, 5, (0, 0, 0), 14)
    page.insert_image(page.rect, stream=_png(scan))
    img = render_page(doc, 0)
    assert img.source == "embedded"
    assert img.raw_bytes is not None
