"""Módulo 2 (parte geométrica) — de palabras OCR a líneas y bloques.

Agrupa las palabras en líneas por proximidad vertical y separa las columnas
por huecos horizontales grandes; agrupa líneas en bloques; ordena los bloques
en orden de lectura según el número real de columnas detectado; estima tamaño
de fuente, baseline y estilos (negrita por palabra, cursiva solo por línea); clasifica
título, encabezado, pie, número de página, nota a pie y filete; y marca las
líneas que necesitan re-OCR (cabeceras, notas, baja confianza). Todo en
píxeles de la imagen de entrada.
"""

from __future__ import annotations

import re
from statistics import median

import numpy as np

from .docmodel import DocumentModel
from .model import Block, Line, OcrPage, PageLayout, RawWord

_DESCENDERS = set("gjpqyßçðþ")
_PAGE_NUMBER_RE = re.compile(r"^\d{1,5}$")
_FOOTNOTE_MARKER_RE = re.compile(r"^[*†‡§¶#]\s|^\d{1,3}[.)]\s")
_RULE_CHARS = set("-–—_=─━┄┅┈┉┊┋═")
_SUSPICIOUS_GLYPH_RE = re.compile(r"[A-Za-zÀ-ÿ]:[A-Za-zÀ-ÿ]")
_WORD_HEIGHT_FACTOR = 0.75
_LINE_HEIGHT_FACTOR = 0.72
_BOLD_FACTOR_PAGE = 1.50
_BOLD_FACTOR_LINE = 1.40
_BOLD_FILL_FACTOR = 1.25
_BOLD_MIN_WORD_LEN = 6
_BOLD_MIN_H_FRAC = 0.6
_TITLE_RATIO = 1.35
_ITALIC_THETA_MIN = 0.15  # ~8,5 grados de sesgo hacia la derecha (cursiva real ~0,2-0,3)
_ITALIC_THETA_REL = 0.10
_ITALIC_WORD_THETA = 0.10  # cursiva incrustada en línea recta (D10): rectas miden 0,0, cursivas 0,05-0,20
_ITALIC_WORD_REL = 0.05
_ITALIC_WORD_MIN_H = 8
_ITALIC_WORD_MIN_LEN = 3
_ITALIC_SHORT_LEN = 2
_UPRIGHT_MAX = 0.02  # palabra recta dentro de una línea en cursiva (medido: 0,00 exacto)  # 'No' de "No logo": solo junto a otra palabra en cursiva
_ITALIC_MIN_WORD_H = 5
FOOTNOTE_ZONE_FRAC = 0.80
_FOOTNOTE_SIZE_RATIO = 0.9
LOW_CONF_FLOOR = 5.0
_LOW_CONF_FLOOR = LOW_CONF_FLOOR  # alias interno


def _is_rule_text(text: str) -> bool:
    t = text.strip()
    return len(t) >= 2 and all(ch in _RULE_CHARS for ch in t)


def is_suspicious_word(text: str) -> bool:
    """Palabras con glifos imposibles (p. ej. 'd:v', 'trabaja:') que suelen ser
    un 'r' mal reconocido: candidatos a re-OCR del recorte."""
    return bool(_SUSPICIOUS_GLYPH_RE.search(text))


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
        lines.append(Line(words=segment, bbox=bbox, font_px=font_px, baseline_px=_estimate_baseline(segment, bbox)))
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


def _ink_fill(binary: np.ndarray, bbox) -> float:
    """Fracción de tinta dentro del bbox de la palabra (densidad de negro)."""
    x0, y0, x1, y1 = (int(v) for v in bbox)
    x0, y0 = max(0, x0), max(0, y0)
    x1 = min(binary.shape[1], x1)
    y1 = min(binary.shape[0], y1)
    crop = binary[y0:y1, x0:x1]
    if crop.size == 0:
        return 0.0
    return float((crop > 0).mean())


def mark_bold(lines: list[Line], binary: np.ndarray | None, body_font_px: float = 0.0) -> None:
    """Marca en negrita palabras con trazo claramente más grueso que la mediana
    de página Y que la mediana de su propia línea (doble contraste de trazo),
    con relleno de tinta claramente mayor que el de su línea, palabras de
    >= 6 letras y altura >= 60 % del cuerpo: en escaneos ruidosos las palabras
    cortas ('de', 'como') falsean por la anatomía de las letras. La línea
    hereda la mayoría."""
    if binary is None:
        return
    ratios = [
        (ln, w, _stroke_ratio(binary, (w.x0, w.y0, w.x1, w.y1)), _ink_fill(binary, (w.x0, w.y0, w.x1, w.y1)))
        for ln in lines
        for w in ln.words
    ]
    valid = [r for _, _, r, _ in ratios if r > 0]
    if not valid:
        return
    page_med = median(valid)
    page_fill_med = median([f for _, _, r, f in ratios if r > 0])
    min_h = _BOLD_MIN_H_FRAC * body_font_px if body_font_px > 0 else _ITALIC_MIN_WORD_H
    for ln in lines:
        line_ratios = [r for l2, _, r, _ in ratios if l2 is ln and r > 0]
        line_fills = [f for l2, _, r, f in ratios if l2 is ln and r > 0]
        line_med = median(line_ratios) if line_ratios else page_med
        line_fill_med = median(line_fills) if line_fills else page_fill_med
        for l2, w, r, f in ratios:
            if l2 is not ln or r <= 0:
                continue
            if (
                len(w.text.strip()) >= _BOLD_MIN_WORD_LEN
                and w.h >= min_h
                and r > page_med * _BOLD_FACTOR_PAGE
                and r > line_med * _BOLD_FACTOR_LINE
                and f > line_fill_med * _BOLD_FILL_FACTOR
            ):
                w.bold = True
        n_bold = sum(1 for w in ln.words if w.bold)
        if n_bold > len(ln.words) / 2:
            ln.bold = True
            for w in ln.words:
                w.bold = True


def _line_slant(binary: np.ndarray, bbox) -> float | None:
    """Sesgo de una línea por PROYECCIÓN VERTICAL (robusto): para cada ángulo
    candidato theta se esquiva el recorte (x' = x + theta*y) y se mide la
    concentración de la proyección en columnas (suma de cuadrados). El texto
    recto concentra en theta ~ 0; la cursiva (que se inclina a la derecha abajo)
    concentra en theta positivo (~0,2-0,3). A diferencia del borde izquierdo por
    fila (Theil-Sen sobre xmin), la proyección usa TODA la tinta de la línea y no
    se falsea con acentos (É, è) o comas del borde izquierdo: en el extracto
    Vidal daba falsas cursivas de hasta -1,1 con borde izquierdo y 0,00 con
    proyección. Devuelve None si hay poca tinta."""
    import cv2

    x0, y0, x1, y1 = (int(v) for v in bbox)
    x0, y0 = max(0, x0 - 1), max(0, y0 - 1)
    x1 = min(binary.shape[1], x1 + 1)
    y1 = min(binary.shape[0], y1 + 1)
    crop = (binary[y0:y1, x0:x1] > 0).astype(np.float32)
    h, w = crop.shape
    if h < 3 or w < 3 or crop.sum() < 30:
        return None
    best_theta, best_score = 0.0, -1.0
    for theta in np.arange(-1.0, 1.01, 0.05):
        m = np.float32([[1, theta, 0], [0, 1, 0]])
        shifted = cv2.warpAffine(crop, m, (w, h), flags=cv2.INTER_LINEAR, borderValue=0)
        colsum = shifted.sum(axis=0)
        score = float((colsum**2).sum())
        if score > best_score:
            best_score, best_theta = score, float(theta)
    return best_theta


def mark_italic(lines: list[Line], binary: np.ndarray | None) -> None:
    """Cursiva por proyección vertical sobre la TINTA (``binary`` debe ser la
    máscara de tinta real; el halo de ``clean_image`` falseaba la medida).

    1. Línea: theta >= max(0,15, mediana de página + 0,10) -> línea en cursiva
       (salvo versales). Recto ~0; cursiva real 0,2-0,3.
    2. En una línea en cursiva, la palabra que mide recta (<= ``_UPRIGHT_MAX``)
       vuelve a redonda: 'Night Draws Near, de Anthony Shadid; Imperial Life'
       medía 0,20 / 0,00 / 0,25 palabra a palabra.
    3. En una línea recta, cursiva incrustada por palabra (umbral relativo a la
       línea; cortas de 2 letras solo junto a otra cursiva).
    La inclinación medida queda en ``RawWord.slant`` (evidencia para la puerta
    de estilos de salida)."""
    if binary is None:
        return
    line_thetas: dict[int, float] = {}
    for ln in lines:
        t = _line_slant(binary, ln.bbox)
        if t is not None:
            line_thetas[id(ln)] = t
    if not line_thetas:
        return
    page_median = float(median(line_thetas.values()))
    theta_threshold = max(_ITALIC_THETA_MIN, page_median + _ITALIC_THETA_REL)
    for ln in lines:
        t = line_thetas.get(id(ln))
        if t is None or t < theta_threshold:
            continue
        letters = [c for c in ln.text if c.isalpha()]
        if letters and sum(c.isupper() for c in letters) / len(letters) > 0.9:
            continue  # línea en VERSALES (títulos): la proyección se falsea (É, È)
        ln.italic = True
        for w in ln.words:
            w.italic = True
            if len(w.text.strip()) >= _ITALIC_SHORT_LEN and w.h >= _ITALIC_WORD_MIN_H:
                w.slant = _line_slant(binary, (w.x0, w.y0, w.x1, w.y1))
        # solo con CONTRASTE dentro de la línea (otras palabras sí miden cursiva):
        # si la medida por palabra falla para todas, la línea sigue en cursiva
        if any(w.slant is not None and w.slant >= theta_threshold for w in ln.words):
            for w in ln.words:
                if w.slant is not None and w.slant <= _UPRIGHT_MAX:
                    w.italic = False
    # cursiva incrustada en línea recta (D10): por palabra con la MISMA proyección,
    # umbral relativo al de la línea (medido en vidal: palabra cursiva 0,20, resto 0,00)
    for ln in lines:
        if ln.italic:
            continue
        line_theta = line_thetas.get(id(ln)) or 0.0
        word_thr = max(_ITALIC_WORD_THETA, line_theta + _ITALIC_WORD_REL)
        thetas: list[float | None] = []
        for w in ln.words:
            if len(w.text.strip()) < _ITALIC_SHORT_LEN or w.h < _ITALIC_WORD_MIN_H:
                thetas.append(None)
                continue
            wt = _line_slant(binary, (w.x0, w.y0, w.x1, w.y1))
            w.slant = wt
            thetas.append(wt)
            if wt is not None and wt >= word_thr and len(w.text.strip()) >= _ITALIC_WORD_MIN_LEN:
                w.italic = True
        # palabras cortas ('No' de "No logo") solo si su propia inclinación pasa
        # el umbral Y es contigua a una palabra en cursiva: aisladas ('yo') no
        for k, w in enumerate(ln.words):
            wt = thetas[k]
            if w.italic or wt is None or wt < word_thr:
                continue
            if len(w.text.strip()) >= _ITALIC_WORD_MIN_LEN:
                continue
            prev_it = k > 0 and ln.words[k - 1].italic
            next_it = k + 1 < len(ln.words) and ln.words[k + 1].italic
            if prev_it or next_it:
                w.italic = True


def mark_rules(lines: list[Line], body_font_px: float) -> None:
    """Detecta filetes horizontales que el OCR devolvió como TEXTO de guiones.

    La detección geométrica sobre líneas con texto real queda deliberadamente
    desactivada: una línea de texto delgada y ancha no es un filete (causó las
    barras negras falsas R10). Los filetes sin texto los detecta detect_rules().
    """
    for ln in lines:
        if ln.kind == "rule":
            continue
        if _is_rule_text(ln.text):
            ln.kind = "rule"


def _is_rule_component(w: int, h: int, area: int, img_w: int, img_h: int) -> bool:
    """Un componente del abierto horizontal es filete si es fino y ancho con
    densidad de tinta > 50% del bbox. Si es casi sólido (>= 90%) se relaja el
    ancho mínimo: recupera filetes reales troceados en segmentos cortos (p. ej.
    el de la nota al pie de p8)."""
    if h < 2 or h > 0.02 * img_h:
        return False
    fill = area / max(1, w * h)
    if fill <= 0.5:
        return False
    min_w = 0.02 * img_w if fill >= 0.9 else 0.05 * img_w
    return w >= min_w


def _overlaps_line(bbox: tuple[float, float, float, float], lines: list[Line]) -> bool:
    """Exclusión por SOLAPE real con el bbox de una línea de texto (no solo por
    centro): un componente que cae dentro de una línea es texto (serifs de las
    letras, R10), no un filete."""
    x0, y0, x1, y1 = bbox
    w = max(1.0, x1 - x0)
    h = max(1.0, y1 - y0)
    for e in lines:
        iw = min(x1, e.bbox[2]) - max(x0, e.bbox[0])
        ih = min(y1, e.bbox[3]) - max(y0, e.bbox[1])
        if iw > 0.3 * w and ih > 0.5 * h:
            return True
    return False


def _row_isolation(binary: np.ndarray, x: int, y: int, w: int, h: int) -> float:
    """Fracción de la tinta de las filas del componente que cae dentro de su
    propio rango x: ~1.0 si el componente es la única tinta de esas filas (un
    filete aislado), y baja si comparte fila con el resto de una línea de texto
    (serifs/fragmentos, R10)."""
    band = binary[y : y + h, :]
    total = int((band > 0).sum())
    if total == 0:
        return 0.0
    inside = int((band[:, x : x + w] > 0).sum())
    return inside / total


def _clear_above(binary: np.ndarray, x: int, y: int, w: int, img_h: int) -> bool:
    """True si la banda inmediatamente superior al componente está vacía dentro
    de su rango x: un filete real va precedido de un hueco en blanco; una fila de
    serifs va pegada al cuerpo de las letras (tinta justo encima). La banda
    termina en y-1 porque el abierto desplaza el componente 1 px hacia abajo."""
    d = max(10, int(0.004 * img_h))
    band = binary[max(0, y - d) : max(0, y - 1), x : x + w]
    if band.size == 0:
        return True
    return (band > 0).mean() < 0.02


def _inside_word(bbox, lines: list[Line]) -> bool:
    """True si el candidato a filete cae dentro de la caja de una palabra OCR (más
    de la mitad de su ancho): es el borde de unos glifos (p. ej. la parte alta de
    un número de índice "411" a baja resolución), no un filete."""
    x0, y0, x1, y1 = bbox
    for ln in lines:
        for w in ln.words:
            ix = min(x1, w.x1) - max(x0, w.x0)
            # el borde superior de los glifos puede quedar justo encima de la caja
            if ix > 0.5 * (x1 - x0) and w.y0 - 0.25 * (w.y1 - w.y0) <= (y0 + y1) / 2 <= w.y1:
                return True
    return False


def detect_rules(binary: np.ndarray, img_w: int, img_h: int, existing: list[Line]) -> list[Line]:
    """Detecta filetes horizontales por morfología (líneas finas y anchas de tinta)
    aunque el OCR no haya producido ninguna palabra para ellos.

    A prueba de serifs (R10) y de líneas de texto no reclamadas por el OCR: un
    componente solo se acepta como filete si es la única tinta de sus filas
    (aislamiento de fila >= 60 %), aunque su bbox solape el de una línea OCR
    (el filete de la nota al pie de p8 queda dentro del bbox de la primera
    línea de la nota). Densidad > 50% del bbox + ancho mínimo relajado para
    componentes casi sólidos."""
    import cv2

    kw = max(15, img_w // 50)
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kw, 2))
    opened = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(opened, 8)
    rules: list[Line] = []
    for k in range(1, n):
        x, y, w, h, area = stats[k]
        if not _is_rule_component(w, h, area, img_w, img_h):
            continue
        bbox = (float(x), float(y), float(x + w), float(y + h))
        if any(e.kind == "rule" and e.bbox == bbox for e in existing):
            continue
        if _row_isolation(binary, x, y, w, h) < 0.6:
            continue
        if not _clear_above(binary, x, y, w, img_h):
            continue
        rules.append(Line(words=[], bbox=bbox, kind="rule"))
    return rules


def _classify(line: Line, img_h: int, body_font_px: float) -> str:
    cy = (line.bbox[1] + line.bbox[3]) / 2
    if _is_rule_text(line.text):
        return "rule"
    if cy < 0.07 * img_h:
        return "page_number" if _PAGE_NUMBER_RE.match(line.text.strip()) else "header"
    if cy > 0.93 * img_h:
        return "page_number" if _PAGE_NUMBER_RE.match(line.text.strip()) else "footer"
    if (
        cy > FOOTNOTE_ZONE_FRAC * img_h
        and body_font_px > 0
        and (line.font_px < body_font_px * _FOOTNOTE_SIZE_RATIO or _FOOTNOTE_MARKER_RE.match(line.text.strip()))
    ):
        return "footnote"
    if body_font_px > 0 and line.font_px > body_font_px * _TITLE_RATIO:
        return "title"
    return "body"


def _detect_column_boundaries(lines: list[Line], img_w: int) -> list[float]:
    """Detecta los huecos verticales que separan columnas a partir de los bordes
    izquierdos de las líneas de CUERPO/TÍTULO (cabeceras, pies y notas no cuentan:
    creaban columnas fantasma y rompían el orden de lectura, H5).

    Un hueco solo es columna REAL si hay líneas suficientes a AMBOS lados (>= 3 y
    >= 15 % del total): en una página de una columna con párrafos sangrados, un
    único x0 atípico no debe crear columnas fantasma que reordenen la lectura."""
    body_lines = [ln for ln in lines if ln.kind in ("body", "title")]
    x0s = sorted(ln.bbox[0] for ln in body_lines if ln.bbox[2] - ln.bbox[0] < 0.9 * img_w)
    if len(x0s) < 6:
        return []
    boundaries: list[float] = []
    prev = x0s[0]
    for x in x0s[1:]:
        if x - prev > 0.08 * img_w:
            cand = (prev + x) / 2
            left = sum(1 for v in x0s if v < cand)
            right = len(x0s) - left
            if left >= 3 and right >= 3 and left >= 0.15 * len(x0s) and right >= 0.15 * len(x0s):
                boundaries.append(cand)
        prev = x
    return boundaries


def _merge_footnote_block(blocks: list[Block]) -> list[Block]:
    """Une TODAS las líneas de nota al pie en UN único bloque (Paso 5, D7): dentro
    de la nota el orden de lectura es solo por y, nunca por columnas."""
    fn_lines: list[Line] = []
    rest: list[Block] = []
    for b in blocks:
        keep = [ln for ln in b.lines if ln.kind != "footnote"]
        fn_lines.extend(ln for ln in b.lines if ln.kind == "footnote")
        if keep:
            b.lines = keep
            b.bbox = (
                min(ln.bbox[0] for ln in keep),
                min(ln.bbox[1] for ln in keep),
                max(ln.bbox[2] for ln in keep),
                max(ln.bbox[3] for ln in keep),
            )
            rest.append(b)
    if fn_lines:
        fn_lines.sort(key=lambda ln: ln.bbox[1])
        rest.append(
            Block(
                lines=fn_lines,
                bbox=(
                    min(ln.bbox[0] for ln in fn_lines),
                    min(ln.bbox[1] for ln in fn_lines),
                    max(ln.bbox[2] for ln in fn_lines),
                    max(ln.bbox[3] for ln in fn_lines),
                ),
            )
        )
    return rest


def _sort_blocks_reading_order(blocks: list[Block], lines: list[Line], img_w: int) -> list[Block]:
    """Orden de lectura: cuerpo por columnas reales detectadas (si hay varias) y
    dentro de cada columna por y; la región de nota al pie va SIEMPRE al final y
    solo ordenada por y (nunca el sort de columnas dentro de la nota)."""
    boundaries = _detect_column_boundaries(lines, img_w)
    foot_ids = {id(b) for b in blocks if any(ln.kind == "footnote" for ln in b.lines)}
    rest = [b for b in blocks if id(b) not in foot_ids]
    foot = [b for b in blocks if id(b) in foot_ids]
    if len(boundaries) <= 1:
        rest = sorted(rest, key=lambda b: b.bbox[1])
    else:

        def col_of(b: Block) -> int:
            cx = (b.bbox[0] + b.bbox[2]) / 2
            return sum(1 for bd in boundaries if cx > bd)

        rest = sorted(rest, key=lambda b: (col_of(b), b.bbox[1]))
    return rest + sorted(foot, key=lambda b: b.bbox[1])


def _rule_position_ok(
    bbox: tuple[float, float, float, float],
    lines: list[Line],
    img_w: int,
    img_h: int,
    text_box: tuple[float, float, float, float] | None,
) -> bool:
    """Verificación de POSICIÓN de un filete (Tarea 5.3/5.4, segunda barrera anti-R10):
    un filete solo existe en la zona de notas al pie (y > 80 %), dentro de la caja de
    texto común del documento e inmediatamente encima de un bloque de letra más
    pequeña. Fuera de ahí es anómalo por posición, da igual su densidad de tinta."""
    cy = (bbox[1] + bbox[3]) / 2
    if cy < FOOTNOTE_ZONE_FRAC * img_h:
        return False
    if text_box is not None:
        tx0, ty0, tx1, ty1 = text_box
        if bbox[0] < tx0 * img_w - 0.02 * img_w or bbox[2] > tx1 * img_w + 0.02 * img_w:
            return False
        if bbox[1] < ty0 * img_h - 0.02 * img_h or bbox[3] > ty1 * img_h + 0.02 * img_h:
            return False
    below = [
        ln
        for ln in lines
        if ln.kind == "footnote" and ln.bbox[1] >= bbox[1] - 2 and ln.bbox[1] - bbox[3] < 0.10 * img_h
    ]
    return bool(below)


def build_layout(
    ocr: OcrPage,
    binary: np.ndarray | None = None,
    min_conf: float = 40.0,
    native_binary: np.ndarray | None = None,
    native_scale: float = 1.0,
    model: DocumentModel | None = None,
    ink: np.ndarray | None = None,
) -> PageLayout:
    """Construye la jerarquía líneas/bloques de una página OCR, en orden de lectura.

    Las palabras con confianza entre ``_LOW_CONF_FLOOR`` y ``min_conf`` se
    conservan pero se marcan ``low_conf`` (nunca se pierden silenciosamente).
    Si se pasa ``native_binary`` (binario a resolución nativa) con
    ``native_scale`` > 1, los filetes morfológicos se detectan a resolución
    nativa (un filete fino de 1-2 px puede perderse al reescalar el binario a
    dpi de OCR) y sus bboxes se reescalan a la escala de ``ocr``. Si se pasa
    ``model`` (modelo del documento), la clasificación de título/nota usa el
    tamaño de cuerpo GLOBAL del modelo y los filetes se filtran por posición
    (zona de notas + caja de texto común). ``ink`` es la máscara de TINTA real
    (Otsu) en la escala del OCR: la cursiva se mide sobre ella. ``binary`` sale de
    un umbral adaptativo sobre la imagen invertida y marca un HALO alrededor de
    cada letra, que deforma la proyección según la forma de la palabra ('logo'
    medía 0,00 sobre el halo y 0,25 sobre la tinta; 'Nation' 0,25 en ambas).
    """
    words = [w for w in ocr.words if w.text.strip() and w.conf >= _LOW_CONF_FLOOR]
    for w in words:
        w.low_conf = w.conf < min_conf
    lines = group_lines(words)
    sizes = sorted(ln.font_px for ln in lines if len(ln.words) >= 3)
    body_font_px = float(median(sizes)) if sizes else (median([ln.font_px for ln in lines]) if lines else 0.0)
    mark_bold(lines, binary, body_font_px)
    mark_rules(lines, body_font_px)
    mark_italic(lines, ink if ink is not None else binary)
    body_ref = model.body_font_px if model is not None and model.body_font_px > 0 else body_font_px
    for ln in lines:
        if ln.kind != "rule":
            ln.kind = _classify(ln, ocr.img_h, body_ref)
        low_ratio = sum(1 for w in ln.words if w.low_conf) / max(1, len(ln.words))
        ln.needs_refine = ln.kind in ("header", "footer", "page_number", "footnote") or low_ratio > 0.3
    text_rules = [ln for ln in lines if ln.kind == "rule"]
    if native_binary is not None and native_scale > 1.0:
        nh, nw = native_binary.shape[:2]
        morph_rules = [
            Line(words=[], bbox=tuple(v * native_scale for v in r.bbox), kind="rule")
            for r in detect_rules(native_binary, nw, nh, lines)
        ]
    else:
        morph_rules = detect_rules(binary, ocr.img_w, ocr.img_h, lines) if binary is not None else []
    morph_rules = [r for r in morph_rules if not _inside_word(r.bbox, lines)]
    text_box = model.text_box if model is not None else None
    morph_rules = [r for r in morph_rules if _rule_position_ok(r.bbox, lines, ocr.img_w, ocr.img_h, text_box)]
    rules = text_rules + morph_rules
    blocks = group_blocks([ln for ln in lines if ln.kind != "rule"])
    blocks = _merge_footnote_block(blocks)
    for blk in blocks:
        blk.bold = sum(1 for ln in blk.lines if ln.bold) > len(blk.lines) / 2
    blocks = _sort_blocks_reading_order(blocks, lines, ocr.img_w)
    return PageLayout(blocks=blocks, img_w=ocr.img_w, img_h=ocr.img_h, body_font_px=body_font_px, rules=rules)
