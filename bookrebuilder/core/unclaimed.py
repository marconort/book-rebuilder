"""Tinta de texto que el OCR no reclamó (palabras perdidas en silencio).

Medido en el libro con sumario: el OCR descarta palabras de confianza ínfima
("tsunami»" leída '¿sunarit>' con conf. 3, "Estados" con conf. 0) y otras ni
las ve (los números de entrada "1." ... "5." a 86 dpi). Antes desaparecían sin
dejar rastro. Aquí se localizan como manchas de tinta del tamaño de una palabra,
en el renglón de una línea de texto, que ninguna palabra OCR cubre: se conservan
como recorte de imagen en su sitio (criterio conservador: imagen, no texto
dudoso, y nunca pérdida).
"""

from __future__ import annotations

import cv2
import numpy as np

MIN_H_REL = 0.45  # alto mínimo de la mancha relativo a la altura típica de palabra
MAX_H_REL = 1.6
MIN_W_REL = 0.35
MIN_FILL = 0.10
NEAR_LINE_REL = 4.0  # distancia horizontal máxima a la línea, en alturas de palabra
WORD_PAD_REL = 0.12
EDGE_GAP_REL = 0.25


def _ink_mask(gray: np.ndarray) -> np.ndarray:
    bg = int(np.median(gray))
    flag = cv2.THRESH_BINARY if bg < 128 else cv2.THRESH_BINARY_INV
    return cv2.threshold(gray, 0, 255, flag | cv2.THRESH_OTSU)[1]


def _box_overlap(a, b) -> float:
    ix = min(a[2], b[2]) - max(a[0], b[0])
    iy = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, ix) * max(0.0, iy)


def unclaimed_text_regions(
    gray: np.ndarray, layout, ocr_words, floor: float, exclude_boxes=()
) -> list[tuple[float, float, float, float]]:
    """Cajas (px de ``gray``) de palabras que se perderían en silencio:

    A) palabras que el OCR SÍ devolvió pero con confianza bajo ``floor`` (se
       descartan del layout): con tinta real y tamaño de palabra -> imagen;
    B) tinta que NINGUNA palabra OCR cubre, en el extremo de una línea (antes de
       su inicio o tras su final) y separada de toda palabra: p. ej. los números
       de entrada "1." de un índice que el OCR ni detecta. Dentro de la línea no
       se busca: ahí la tinta suelta es casi siempre un trozo de letra que la
       caja de su palabra no cubre del todo (falsos positivos medidos).

    ``exclude_boxes``: figuras, filetes y regiones ya conservadas como imagen."""
    lines = [ln for b in layout.blocks for ln in b.lines if ln.words and ln.kind != "rule"]
    if not lines:
        return []
    kept = [w for ln in lines for w in ln.words]
    h_med = float(np.median([w.y1 - w.y0 for w in kept]))
    if h_med <= 0:
        return []
    ink = _ink_mask(gray)
    H, W = ink.shape
    pad = int(round(WORD_PAD_REL * h_med))

    def ink_fill(box) -> float:
        x0, y0, x1, y1 = (int(v) for v in box)
        crop = ink[max(0, y0) : min(H, y1), max(0, x0) : min(W, x1)]
        return float(crop.mean()) / 255.0 if crop.size else 0.0

    def in_line_row(cy: float):
        for ln in lines:
            if ln.bbox[1] <= cy <= ln.bbox[3]:
                return ln
        return None

    out: list[tuple[float, float, float, float]] = []
    excl = list(exclude_boxes)
    # A) palabras descartadas por confianza ínfima
    for w in ocr_words:
        if w.conf >= floor or not w.text.strip():
            continue
        h, wd = w.y1 - w.y0, w.x1 - w.x0
        if not (MIN_H_REL * h_med <= h <= MAX_H_REL * h_med and wd >= MIN_W_REL * h_med):
            continue
        box = (w.x0, w.y0, w.x1, w.y1)
        area = max(1, wd * h)
        if any(_box_overlap(box, (k.x0, k.y0, k.x1, k.y1)) > 0.3 * area for k in kept):
            continue
        if any(_box_overlap(box, e) > 0.3 * area for e in excl):
            continue
        if ink_fill(box) < MIN_FILL or in_line_row((w.y0 + w.y1) / 2) is None:
            continue
        out.append((float(w.x0 - pad), float(w.y0 - pad), float(w.x1 + pad), float(w.y1 + pad)))
    # B) tinta sin palabra en los extremos de una línea
    covered = ink.copy()
    for w in ocr_words:
        covered[max(0, w.y0 - pad) : min(H, w.y1 + pad), max(0, w.x0 - pad) : min(W, w.x1 + pad)] = 0
    for box in [*excl, *out]:
        x0, y0, x1, y1 = (int(v) for v in box)
        covered[max(0, y0 - pad) : min(H, y1 + pad), max(0, x0 - pad) : min(W, x1 + pad)] = 0
    k = max(3, int(round(0.35 * h_med)))
    merged = cv2.dilate(covered, cv2.getStructuringElement(cv2.MORPH_RECT, (k, 1)))
    n, _, st, _ = cv2.connectedComponentsWithStats(merged, 8)
    gap_min = EDGE_GAP_REL * h_med
    for i in range(1, n):
        x, y, w, h, _ = st[i]
        if not (MIN_H_REL * h_med <= h <= MAX_H_REL * h_med and w >= MIN_W_REL * h_med):
            continue
        if float(covered[y : y + h, x : x + w].mean()) / 255.0 < MIN_FILL:
            continue
        ln = in_line_row(y + h / 2)
        if ln is None:
            continue
        lx0, _, lx1, _ = ln.bbox
        left = x + w <= lx0 - gap_min and x >= lx0 - NEAR_LINE_REL * h_med
        right = x >= lx1 + gap_min and x <= lx1 + NEAR_LINE_REL * h_med
        if left or right:
            out.append((float(x - pad), float(y - pad), float(x + w + pad), float(y + h + pad)))
    return out
