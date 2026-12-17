"""Módulo 5 — detección y conservación de ilustraciones.

Heurística (reimplementada de forma independiente): la tinta que el OCR no
reclamó como texto es candidata a figura. Se enmascaran las cajas de las
palabras, se cierran los huecos con morfología y se filtran los contornos por
área, aspecto y densidad de tinta. Si la clasificación es dudosa se marca la
región como ``dubious`` y se conserva igualmente salvo en modo agresivo.
"""

from __future__ import annotations

import cv2
import numpy as np

from .model import FigureRegion, OcrPage


def _merge_overlapping(rects: list[tuple[float, float, float, float]]) -> list[tuple[float, float, float, float]]:
    boxes = [list(r) for r in rects]
    merged = True
    while merged:
        merged = False
        out: list[list[float]] = []
        for b in boxes:
            placed = False
            for o in out:
                if not (b[2] < o[0] or b[0] > o[2] or b[3] < o[1] or b[1] > o[3]):
                    o[0], o[1] = min(o[0], b[0]), min(o[1], b[1])
                    o[2], o[3] = max(o[2], b[2]), max(o[3], b[3])
                    placed = True
                    merged = True
                    break
            if not placed:
                out.append(b)
        boxes = out
    return [(b[0], b[1], b[2], b[3]) for b in boxes]


def _looks_like_text(roi: np.ndarray) -> bool:
    """Heurística: el texto produce muchas bandas horizontales de tinta
    (una por línea); los dibujos y fotos producen pocas bandas anchas."""
    if roi.size == 0:
        return False
    profile = (roi > 0).sum(axis=1)
    if profile.max() <= 0:
        return False
    thresh = max(1, int(0.15 * profile.max()))
    above = profile >= thresh
    bands = 0
    prev = False
    for v in above:
        if v and not prev:
            bands += 1
        prev = bool(v)
    return bands >= 4


def detect_figures(
    binary: np.ndarray,
    ocr: OcrPage,
    min_area_frac: float = 0.008,
    max_area_frac: float = 0.85,
    keep_dubious: bool = True,
) -> list[FigureRegion]:
    """Detecta regiones gráficas en la máscara binaria, excluyendo el texto OCR.

    Se descartan: regiones sólidas (manchas de tinta, densidad > 0,5), regiones
    que tocan el borde de la página (sombras del escáner) y regiones con
    aspecto de texto (bandas horizontales), que no son ilustraciones.
    """
    h, w = binary.shape
    page_area = float(h * w)
    text_mask = np.zeros((h, w), np.uint8)
    pad = max(2, int(0.004 * max(h, w)))
    for word in ocr.words:
        x0 = max(0, word.x0 - pad)
        y0 = max(0, word.y0 - pad)
        x1 = min(w, word.x1 + pad)
        y1 = min(h, word.y1 + pad)
        text_mask[y0:y1, x0:x1] = 255
    non_text = cv2.bitwise_and(binary, cv2.bitwise_not(text_mask))

    k = max(5, int(0.012 * max(h, w)))
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
    blobs = cv2.morphologyEx(non_text, cv2.MORPH_CLOSE, kernel)
    blobs = cv2.dilate(blobs, kernel)

    contours, _ = cv2.findContours(blobs, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    rects: list[tuple[float, float, float, float]] = []
    for c in contours:
        x, y, bw, bh = cv2.boundingRect(c)
        area = bw * bh
        area_frac = area / page_area
        if area_frac < min_area_frac or area_frac > max_area_frac:
            continue
        aspect = max(bw, bh) / max(1, min(bw, bh))
        if aspect > 8:
            continue
        roi = non_text[y : y + bh, x : x + bw]
        if roi.size == 0:
            continue
        density = float((roi > 0).mean())
        if density < 0.02:
            continue
        if density > 0.5:
            continue
        margin = int(0.015 * max(h, w))
        if x <= margin or y <= margin or x + bw >= w - margin or y + bh >= h - margin:
            continue
        if _looks_like_text(roi):
            continue
        rects.append((x, y, x + bw, y + bh))

    regions: list[FigureRegion] = []
    for r in _merge_overlapping(rects):
        area_frac = (r[2] - r[0]) * (r[3] - r[1]) / page_area
        x0, y0, x1, y1 = (int(v) for v in r)
        roi = non_text[y0:y1, x0:x1]
        density = float((roi > 0).mean()) if roi.size else 0.0
        dubious = area_frac < 2 * min_area_frac or density < 0.04
        if dubious and not keep_dubious:
            continue
        regions.append(FigureRegion(bbox=r, kind="lineart", dubious=dubious))
    return regions


def classify_figure(color_img: np.ndarray, bbox) -> str:
    """Clasifica un recorte como 'photo' (color/medios tonos) o 'lineart'."""
    x0, y0, x1, y1 = (int(v) for v in bbox)
    h, w = color_img.shape[:2]
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    crop = color_img[y0:y1, x0:x1]
    if crop.size == 0:
        return "lineart"
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    saturation = float(hsv[:, :, 1].mean())
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    midtones = float(((gray > 60) & (gray < 200)).mean())
    if saturation > 18 or (midtones > 0.25 and float(gray.std()) > 45):
        return "photo"
    return "lineart"
