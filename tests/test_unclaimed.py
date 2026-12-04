"""Palabras que se perdían en silencio (conf. ínfima o no vistas por el OCR):
se conservan como recorte de imagen sin llevarse el resto de su línea."""

from __future__ import annotations

import cv2
import numpy as np

from bookrebuilder.core.layout import LOW_CONF_FLOOR
from bookrebuilder.core.model import Block, Line, PageLayout, RawWord
from bookrebuilder.core.rebuild import _in_fallback
from bookrebuilder.core.unclaimed import unclaimed_text_regions


def _page_with_words(boxes):
    """Imagen gris (fondo blanco) con un rectángulo de 'tinta' por caja."""
    img = np.full((400, 1200), 255, np.uint8)
    for x0, y0, x1, y1 in boxes:
        # letras simuladas: barras verticales separadas dentro de la caja
        for x in range(x0, x1 - 4, 9):
            cv2.rectangle(img, (x, y0), (x + 4, y1), 0, -1)
    return img


def _layout(words):
    line = Line(words=words, bbox=(min(w.x0 for w in words), 100, max(w.x1 for w in words), 140))
    return PageLayout(blocks=[Block(lines=[line], bbox=line.bbox)], img_w=1200, img_h=400)


def test_dropped_low_conf_word_becomes_image_region():
    kept = [RawWord("Despejando", 100, 100, 300, 140, 95), RawWord("segundo", 320, 100, 460, 140, 93)]
    dropped = RawWord("¿sunarit>", 480, 102, 640, 140, 3)
    img = _page_with_words([(100, 100, 300, 140), (320, 100, 460, 140), (480, 102, 640, 140)])
    regs = unclaimed_text_regions(img, _layout(kept), [*kept, dropped], LOW_CONF_FLOOR)
    assert len(regs) == 1
    x0, _, x1, _ = regs[0]
    assert x0 <= 480 and x1 >= 640


def test_unseen_entry_number_at_line_start_is_kept():
    kept = [RawWord("El", 200, 100, 240, 140, 95), RawWord("laboratorio", 260, 100, 480, 140, 95)]
    img = _page_with_words([(120, 104, 160, 140), (200, 100, 240, 140), (260, 100, 480, 140)])
    regs = unclaimed_text_regions(img, _layout(kept), kept, LOW_CONF_FLOOR)
    assert len(regs) == 1 and regs[0][2] < 200


def test_ink_inside_line_not_covered_by_box_is_not_patched():
    """Un trozo de letra que la caja de su palabra no cubre (dentro de la línea)
    no es una palabra perdida: no se parchea (falsos positivos medidos)."""
    kept = [RawWord("Margaret", 100, 100, 300, 140, 90), RawWord("Halton", 360, 100, 520, 140, 93)]
    img = _page_with_words([(100, 100, 300, 140), (318, 100, 356, 140), (360, 100, 520, 140)])
    assert unclaimed_text_regions(img, _layout(kept), kept, LOW_CONF_FLOOR) == []


def test_word_region_does_not_drop_whole_line():
    words = [RawWord("segundo", 320, 100, 460, 140, 93), RawWord("503", 900, 100, 960, 140, 95)]
    line = Line(words=words, bbox=(320, 100, 960, 140))
    assert not _in_fallback(line, [(470, 95, 650, 145)])  # región de una palabra perdida
    assert _in_fallback(line, [(310, 95, 970, 145)])  # región de línea completa
