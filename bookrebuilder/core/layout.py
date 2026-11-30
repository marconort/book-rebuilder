"""Módulo 2 (parte geométrica) — de palabras OCR a líneas y bloques.

Agrupa las palabras en líneas por proximidad vertical y separa las columnas
por huecos horizontales grandes; agrupa líneas en bloques por solapamiento
horizontal; ordena los bloques en orden de lectura (column-major) y estima
tamaño de fuente, baseline, negrita y tipo de elemento (título, encabezado,
pie, número de página). Todo en píxeles de la imagen de entrada.
"""

from __future__ import annotations

import re
from statistics import median

import numpy as np

from .model import Block, Line, OcrPage, PageLayout, RawWord

_DESCENDERS = set("gjpqy\u00df\u00e7\u00f0\u00fe")
_PAGE_NUMBER_RE = re.compile(r"^\d{1,5}$")
_RULE_CHARS = set(
    "-\u2013\u2014_=\u2500\u2501\u2502\u2503\u2504\u2505\u2506\u2507\u2508\u2509\u250a\u250b\u250c\u250d\u250e\u250f\u2510\u2511\u2512\u2513\u2514\u2515"
)


def _is_rule_text(text: str) -> bool:
    t = text.strip()
    return len(t) >= 2 and all(ch in _RULE_CHARS for ch in t)


_WORD_HEIGHT_FACTOR = 0.75
_LINE_HEIGHT_FACTOR = 0.72
_BOLD_FACTOR = 1.25
_TITLE_RATIO = 1.35
_ITALIC_SLOPE_MIN = 0.10
_ITALIC_SLOPE_REL = 0.06
_ITALIC_MIN_WORD_H = 5
_FOOTNOTE_Y = 0.80
_FOOTNOTE_SIZE_RATIO = 0.9


def _row_segments(words: list[RawWord]) -> list[list[RawWord]]:
    """Agrupa por filas (centro vertical) y segmenta cada fila por huecos grandes."""
    ordered = sorted(words, key=lambda w: (w.cy, w.x0))
    rows: list[list[RawWord]] = []
    for w in ordered:
        if rows:
            row = rows[-1]
            row_cy = sum(x.cy for x in row) / len(row)
            row_h = max(1.0, median(x.h for x in row))
            if abs(w.cy - row_cy) <= 0.5 * max(w.h, row_h):
                row.append(w)
                continue
        rows.append([w])
    segments: list[list[RawWord]] = []
    for row in rows:
        row.sort(key=lambda w: w.x0)
        row_h = max(1.0, median(w.h for w in row))
        gap_limit = 2.5 * row_h
        current: list[RawWord] = [row[0]]
        for w in row[1:]:
            if w.x0 - current[-1].x1 > gap_limit:
                segments.append(current)
                current = [w]
            else:
                current.append(w)
        segments.append(current)
    return segments


def _bbox_of(words: list[RawWord]) -> tuple[float, float, float, float]:
    return (
        min(w.x0 for w in words),
        min(w.y0 for w in words),
        max(w.x1 for w in words),
        max(w.y1 for w in words),
    )


def _estimate_baseline(words: list[RawWord], bbox) -> float:
    med_h = max(1.0, median(w.h for w in words))
    candidates = [w.y1 for w in words if not (set(w.text.lower()) & _DESCENDERS) and w.h >= 0.5 * med_h]
    if len(candidates) >= max(2, len(words) // 3):
        return float(median(candidates))
    return float(bbox[3] - 0.22 * (bbox[3] - bbox[1]))


def group_lines(words: list[RawWord]) -> list[Line]:
    """Agrupa palabras en líneas geométricamente."""
    lines: list[Line] = []
    for segment in _row_segments(words):
        bbox = _bbox_of(segment)
        med_h = max(1.0, median(w.h for w in segment))
        line_h = bbox[3] - bbox[1]
        font_px = 0.5 * (med_h / _WORD_HEIGHT_FACTOR + line_h * _LINE_HEIGHT_FACTOR)
        lines.append(
            Line(
                words=segment,
                bbox=bbox,
                font_px=font_px,
                baseline_px=_estimate_baseline(segment, bbox),
            )
        )
    lines.sort(key=lambda ln: (ln.bbox[1], ln.bbox[0]))
    return lines


def _overlap_ratio(a0: float, a1: float, b0: float, b1: float) -> float:
    inter = max(0.0, min(a1, b1) - max(a0, b0))
    return inter / max(1.0, min(a1 - a0, b1 - b0))


def group_blocks(lines: list[Line]) -> list[Block]:
    """Agrupa líneas en bloques (columnas) por solapamiento horizontal."""
    blocks: list[Block] = []
    for line in sorted(lines, key=lambda ln: (ln.bbox[1], ln.bbox[0])):
        target = None
        best_ratio = 0.0
        for blk in blocks:
            if line.bbox[0] > blk.bbox[2] or line.bbox[2] < blk.bbox[0]:
                continue
            ratio = _overlap_ratio(line.bbox[0], line.bbox[2], blk.bbox[0], blk.bbox[2])
            gap = line.bbox[1] - blk.bbox[3]
            line_h = line.bbox[3] - line.bbox[1]
            if ratio > best_ratio and -line_h < gap < 3.0 * max(1.0, line_h):
                best_ratio = ratio
                target = blk
        if target is not None and best_ratio >= 0.5:
            target.lines.append(line)
            b = target.bbox
            target.bbox = (
                min(b[0], line.bbox[0]),
                min(b[1], line.bbox[1]),
                max(b[2], line.bbox[2]),
                max(b[3], line.bbox[3]),
            )
        else:
            blocks.append(Block(lines=[line], bbox=line.bbox))
    return blocks


def _stroke_ratio(binary: np.ndarray, bbox) -> float:
    import cv2

    x0, y0, x1, y1 = (int(v) for v in bbox)
    x0, y0 = max(0, x0 - 2), max(0, y0 - 2)
    x1 = min(binary.shape[1], x1 + 2)
    y1 = min(binary.shape[0], y1 + 2)
    crop = binary[y0:y1, x0:x1]
    ink = crop > 0
    if ink.sum() < 30:
        return 0.0
    dist = cv2.distanceTransform((ink * 255).astype(np.uint8), cv2.DIST_L2, 3)
    h = max(1.0, bbox[3] - bbox[1])
    return float(dist[ink].mean()) / h


def mark_bold(lines: list[Line], binary: np.ndarray | None) -> None:
    """Marca en negrita las líneas con trazo sensiblemente más grueso que la mediana."""
    if binary is None:
        return
    ratios = [(ln, _stroke_ratio(binary, ln.bbox)) for ln in lines]
    valid = [r for _, r in ratios if r > 0]
    if not valid:
        return
    med = median(valid)
    for ln, r in ratios:
        if r > 0 and r > med * _BOLD_FACTOR:
            ln.bold = True


def _classify(line: Line, img_h: int, body_font_px: float) -> str:
    cy = (line.bbox[1] + line.bbox[3]) / 2
    if _is_rule_text(line.text):
        return "rule"
    if cy < 0.07 * img_h:
        return "page_number" if _PAGE_NUMBER_RE.match(line.text.strip()) else "header"
    if cy > 0.93 * img_h:
        return "page_number" if _PAGE_NUMBER_RE.match(line.text.strip()) else "footer"
    if cy > _FOOTNOTE_Y * img_h and body_font_px > 0 and line.font_px < body_font_px * _FOOTNOTE_SIZE_RATIO:
        return "footnote"
    if body_font_px > 0 and line.font_px > body_font_px * _TITLE_RATIO:
        return "title"
    return "body"


def _word_slant(binary: np.ndarray, bbox) -> float | None:
    """Sesgo de una palabra: pendiente del BORDE IZQUIERDO de tinta por fila,
    estimada con Theil-Sen (mediana de pendientes por pares), robusta ante filas
    con poca tinta. En coordenadas de imagen (y hacia abajo), la cursiva real
    (inclinada a la derecha, como "/") da pendiente NEGATIVA; el texto recto
    da ~0 (con ruido positivo pequeño).

    Devuelve None si la palabra tiene demasiadas pocas filas con tinta.
    """
    x0, y0, x1, y1 = (int(v) for v in bbox)
    x0, y0 = max(0, x0 - 1), max(0, y0 - 1)
    x1 = min(binary.shape[1], x1 + 1)
    y1 = min(binary.shape[0], y1 + 1)
    crop = binary[y0:y1, x0:x1] > 0
    pts = []
    for j in range(crop.shape[0]):
        xs = np.flatnonzero(crop[j])
        if len(xs) >= 1:
            pts.append((j, float(xs.min())))
    if len(pts) < 3:
        return None
    slopes = []
    for a in range(len(pts)):
        ya, xa = pts[a]
        for b in range(a + 1, len(pts)):
            yb, xb = pts[b]
            if yb > ya:
                slopes.append((xb - xa) / (yb - ya))
    if not slopes:
        return None
    return float(median(slopes))


def mark_italic(lines: list[Line], binary: np.ndarray | None) -> None:
    """Marca en cursiva las líneas con sesgo negativo claro respecto a la página.

    El sesgo se calcula por palabra (borde izquierdo + Theil-Sen) y se agrega por
    mediana en la línea. El umbral es negativo y relativo a la mediana de la
    página, de modo que la ligera inclinación global del escaneo/fuente no
    produzca falsas cursivas.
    """
    if binary is None:
        return
    line_slopes: dict[int, float] = {}
    for ln in lines:
        if ln.bold or ln.kind == "rule":
            continue
        word_slopes = [
            s
            for w in ln.words
            if w.h >= _ITALIC_MIN_WORD_H and (s := _word_slant(binary, (w.x0, w.y0, w.x1, w.y1))) is not None
        ]
        if word_slopes:
            line_slopes[id(ln)] = float(median(word_slopes))
    if not line_slopes:
        return
    page_median = float(median(line_slopes.values()))
    threshold = min(-_ITALIC_SLOPE_MIN, page_median - _ITALIC_SLOPE_REL)
    for ln in lines:
        slope = line_slopes.get(id(ln))
        if slope is not None and slope < threshold:
            ln.italic = True


def mark_rules(lines: list[Line], body_font_px: float) -> None:
    """Detecta filetes horizontales finos (separadores de notas a pie, etc.)."""
    for ln in lines:
        if ln.kind == "rule":
            continue
        w = ln.bbox[2] - ln.bbox[0]
        h = ln.bbox[3] - ln.bbox[1]
        if body_font_px > 0 and h < 0.35 * body_font_px and w > 5 * max(1.0, h):
            ln.kind = "rule"


def build_layout(ocr: OcrPage, binary: np.ndarray | None = None, min_conf: float = 40.0) -> PageLayout:
    """Construye la jerarquía líneas/bloques de una página OCR, en orden de lectura."""
    words = [w for w in ocr.words if w.conf >= min_conf and w.text.strip()]
    lines = group_lines(words)
    mark_bold(lines, binary)
    sizes = sorted(ln.font_px for ln in lines if len(ln.words) >= 3)
    body_font_px = float(median(sizes)) if sizes else (median([ln.font_px for ln in lines]) if lines else 0.0)
    mark_rules(lines, body_font_px)
    mark_italic(lines, binary)
    for ln in lines:
        ln.kind = _classify(ln, ocr.img_h, body_font_px)
    blocks = group_blocks(lines)
    mid_x = ocr.img_w / 2
    for blk in blocks:
        blk.bold = sum(1 for ln in blk.lines if ln.bold) > len(blk.lines) / 2
    blocks.sort(key=lambda b: (0 if (b.bbox[0] + b.bbox[2]) / 2 < mid_x else 1, b.bbox[1]))
    return PageLayout(blocks=blocks, img_w=ocr.img_w, img_h=ocr.img_h, body_font_px=body_font_px)
