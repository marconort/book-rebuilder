"""Guías de puntos de índices/sumarios (D14).

Problema medido (pruebas 14/15): en una entrada de índice como
``útiles ........................ 177`` el OCR lee la corrida de puntos como
letras (``0oooocooccrrren``, ``rormcananra``) y, peor, la corrida desorienta a
Tesseract en TODA la línea: se pierden títulos ("útiles", "dictadura") y números
de página, y la página acaba parcheada con recortes de imagen. Limpiar el texto
después no basta.

Solución: detectar las guías en la IMAGEN, antes del OCR, como cadenas de
componentes de tinta pequeños, compactos, de tamaño homogéneo, alineados en una
fila y EQUIESPACIADOS (paso regular). Esa firma no depende de lo que el OCR
crea leer. Después:

1. se borran de la imagen de OCR (y de la máscara nativa usada para figuras),
   así Tesseract lee limpios el título y el número;
2. se eliminan las palabras OCR residuales que caen dentro de la corrida;
3. se dibujan como puntos ``.`` reales en las posiciones medidas, en la línea
   de su entrada, con el número anclado a su borde derecho original.

Reglas conservadoras: corridas de al menos ``MIN_DOTS`` puntos con paso regular
(los puntos suspensivos ``...`` de un texto no lo son); si la entrada pierde su
número (hay tinta a la derecha de la corrida y ninguna palabra OCR la cubre),
esa zona se conserva como imagen y la página se marca REVISAR.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np

MIN_DOTS = 6
DOT_MAX_REL = 0.40  # alto/ancho máximo del punto relativo a la altura típica de letra
DOT_MIN_REL = 0.08
PITCH_MIN_REL = 0.5  # paso entre puntos relativo a la altura típica de letra
PITCH_MAX_REL = 2.2
PITCH_TOL = (0.80, 1.25)
ROW_TOL_REL = 0.15
MIN_FILL = 0.40
ISOLATION_REL = 0.12
TOC_MIN_LEADERS = 2
DOT_H_RATIO = (0.4, 2.5)  # los puntos de un escaneo tenue varían mucho de alto


@dataclass
class LeaderRun:
    """Corrida de puntos guía, en píxeles de la imagen de OCR."""

    xs: list[float]
    cy: float
    pitch: float
    dot_w: float
    dot_h: float
    bbox: tuple[float, float, float, float]
    tail_bbox: tuple[float, float, float, float] | None = None
    attached: bool = field(default=False, compare=False)

    @property
    def x0(self) -> float:
        return self.bbox[0]

    @property
    def x1(self) -> float:
        return self.bbox[2]


def _polarity(gray: np.ndarray) -> tuple[np.ndarray, int]:
    """Máscara de tinta (255) y valor de fondo, sea cual sea la polaridad de la
    imagen (``clean_image`` entrega la tinta en claro sobre fondo oscuro)."""
    bg = int(np.median(gray))
    if bg < 128:
        ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    else:
        ink = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    return ink, bg


def _letter_height(stats: np.ndarray) -> float:
    """Altura típica de letra: mediana de alturas de la mitad de componentes de
    MAYOR área (el ruido de escaneo son muchas motas diminutas que, contadas
    todas, hunden la mediana)."""
    comp = stats[1:]
    comp = comp[comp[:, cv2.CC_STAT_HEIGHT] >= 3]
    if comp.shape[0] < 20:
        return 0.0
    areas = comp[:, cv2.CC_STAT_AREA]
    big = comp[areas >= np.median(areas)]
    return float(np.median(big[:, cv2.CC_STAT_HEIGHT]))


def detect_leaders(gray: np.ndarray) -> list[LeaderRun]:
    """Corridas de puntos guía en una imagen de página (gris, cualquier polaridad)."""
    ink, _ = _polarity(gray)
    n, _, stats, cents = cv2.connectedComponentsWithStats(ink, 8)
    if n < 30:
        return []
    med = _letter_height(stats)
    if med <= 0:
        return []
    xs0 = stats[1:, 0].astype(float)
    ys0 = stats[1:, 1].astype(float)
    xs1 = xs0 + stats[1:, 2]
    ys1 = ys0 + stats[1:, 3]
    big = stats[1:, 3] > DOT_MAX_REL * med
    gap = ISOLATION_REL * med
    dots = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        if not (DOT_MIN_REL * med <= h <= DOT_MAX_REL * med and DOT_MIN_REL * med <= w <= DOT_MAX_REL * med):
            continue
        if not 0.5 <= w / max(1, h) <= 2.0 or area / max(1, w * h) < MIN_FILL:
            continue
        # aislado: ningún glifo grande pegado (descarta serifas y trozos de letra
        # o de cifra que a baja resolución quedan sueltos, p. ej. el pie de un "1")
        near = big & (xs0 < x + w + gap) & (xs1 > x - gap) & (ys0 < y + h + gap) & (ys1 > y - gap)
        if near.any():
            continue
        dots.append((float(cents[i][0]), float(cents[i][1]), int(w), int(h), (x, y, x + w, y + h)))
    if len(dots) < MIN_DOTS:
        return []
    big_boxes = np.stack([xs0[big], ys0[big], xs1[big], ys1[big]], axis=1) if big.any() else np.zeros((0, 4))

    def gap_is_clear(xa: float, xb: float, cy: float) -> bool:
        """Entre dos puntos de una guía solo hay papel: ningún glifo grande
        invade el hueco en la franja de la línea (en un título, siempre lo hay)."""
        if big_boxes.size == 0:
            return True
        hit = (
            (big_boxes[:, 0] < xb)
            & (big_boxes[:, 2] > xa)
            & (big_boxes[:, 1] < cy + 0.2 * med)
            & (big_boxes[:, 3] > cy - 0.6 * med)
        )
        return not hit.any()

    dots.sort(key=lambda d: d[1])
    rows: list[list] = []
    for d in dots:
        if rows and abs(np.mean([e[1] for e in rows[-1]]) - d[1]) <= ROW_TOL_REL * med:
            rows[-1].append(d)
        else:
            rows.append([d])
    runs: list[LeaderRun] = []
    for row in rows:
        if len(row) < MIN_DOTS:
            continue
        row.sort(key=lambda d: d[0])
        used = [False] * len(row)
        for start in range(len(row)):
            if used[start]:
                continue
            chain = [start]
            while True:
                last = row[chain[-1]]
                if len(chain) == 1:
                    lo, hi = PITCH_MIN_REL * med, PITCH_MAX_REL * med
                else:
                    gaps = np.diff([row[k][0] for k in chain])
                    p = float(np.median(gaps))
                    lo, hi = PITCH_TOL[0] * p, PITCH_TOL[1] * p
                nxt = None
                for k in range(chain[-1] + 1, len(row)):
                    if used[k]:
                        continue
                    g = row[k][0] - last[0]
                    if g > hi:
                        break
                    if (
                        g >= lo
                        and DOT_H_RATIO[0] <= row[k][3] / max(1, last[3]) <= DOT_H_RATIO[1]
                        and gap_is_clear(last[0] + last[2] / 2, row[k][0] - row[k][2] / 2, last[1])
                    ):
                        nxt = k
                        break
                if nxt is None:
                    break
                chain.append(nxt)
            if len(chain) < MIN_DOTS:
                continue
            members = [row[k] for k in chain]
            gaps = np.diff([m[0] for m in members])
            if gaps.std() > 0.15 * gaps.mean():
                continue
            for k in chain:
                used[k] = True
            boxes = np.array([m[4] for m in members], dtype=float)
            runs.append(
                LeaderRun(
                    xs=[m[0] for m in members],
                    cy=float(np.median([m[1] for m in members])),
                    pitch=float(np.median(gaps)),
                    dot_w=float(np.median([m[2] for m in members])),
                    dot_h=float(np.median([m[3] for m in members])),
                    bbox=(boxes[:, 0].min(), boxes[:, 1].min(), boxes[:, 2].max(), boxes[:, 3].max()),
                )
            )
    runs = _merge_fragments(runs, med, gap_is_clear)
    for run in runs:
        _extend(run, dots, med, gap_is_clear)
    for run in runs:
        run.tail_bbox = _tail_bbox(stats, n, run, med)
    return runs


MAX_GAP_STEPS = 10


def _extend(run: LeaderRun, dots: list, med: float, gap_is_clear) -> None:
    """Añade a la corrida los puntos aislados de su fila que la prolongan con el
    mismo paso (tolerando un punto perdido): los extremos de una guía suelen
    tener puntos que la cadena estricta no recogió."""
    row = sorted((d for d in dots if abs(d[1] - run.cy) <= ROW_TOL_REL * med), key=lambda d: d[0])
    have = set(round(x, 1) for x in run.xs)
    changed = True
    while changed:
        changed = False
        lo, hi = min(run.xs), max(run.xs)
        for d in row:
            if round(d[0], 1) in have:
                continue
            g = lo - d[0] if d[0] < lo else d[0] - hi
            xa, xb = (d[0], lo) if d[0] < lo else (hi, d[0])
            if (
                g > 0
                and g <= 2.6 * run.pitch
                and abs(g / run.pitch - round(g / run.pitch)) <= 0.3
                and gap_is_clear(xa + d[2] / 2, xb - d[2] / 2, run.cy)
            ):
                run.xs.append(d[0])
                have.add(round(d[0], 1))
                b = d[4]
                run.bbox = (
                    min(run.bbox[0], b[0]),
                    min(run.bbox[1], b[1]),
                    max(run.bbox[2], b[2]),
                    max(run.bbox[3], b[3]),
                )
                changed = True
                break
    run.xs.sort()


def _merge_fragments(runs: list[LeaderRun], med: float, gap_is_clear=None) -> list[LeaderRun]:
    """Une fragmentos de una misma guía: en un escaneo de baja resolución algunos
    puntos se pierden o se funden y la cadena se parte (o se toma un punto sí y
    otro no, con paso doble). Dos fragmentos de la misma fila se unen si sus
    pasos son múltiplos del paso base y el hueco entre ellos es un número entero
    de pasos (como mucho ``MAX_GAP_STEPS``)."""
    runs = sorted(runs, key=lambda r: (round(r.cy / max(1.0, ROW_TOL_REL * med)), r.x0))
    out: list[LeaderRun] = []
    for run in sorted(runs, key=lambda r: r.x0):
        target = None
        for prev in out:
            if abs(prev.cy - run.cy) > ROW_TOL_REL * med or run.x0 <= prev.x1:
                continue
            base = min(prev.pitch, run.pitch)
            ratio = max(prev.pitch, run.pitch) / base
            if abs(ratio - round(ratio)) > 0.12:
                continue
            steps = (run.xs[0] - prev.xs[-1]) / base
            if (
                0.8 <= steps <= MAX_GAP_STEPS
                and abs(steps - round(steps)) <= 0.25
                and (gap_is_clear is None or gap_is_clear(prev.xs[-1] + prev.dot_w, run.xs[0] - run.dot_w, run.cy))
            ):
                target = prev
                break
        if target is None:
            out.append(run)
            continue
        base = min(target.pitch, run.pitch)
        target.xs = target.xs + run.xs
        target.pitch = base
        target.bbox = (
            min(target.bbox[0], run.bbox[0]),
            min(target.bbox[1], run.bbox[1]),
            max(target.bbox[2], run.bbox[2]),
            max(target.bbox[3], run.bbox[3]),
        )
        target.cy = (target.cy + run.cy) / 2
    return out


def dot_positions(run: LeaderRun) -> list[float]:
    """Centros de los puntos a dibujar: paso regular desde el primero hasta el
    último medido (rellena los puntos que la binarización perdió)."""
    first, last = run.xs[0], run.xs[-1]
    n = max(1, int(round((last - first) / run.pitch)))
    step = (last - first) / n
    return [first + k * step for k in range(n + 1)]


def _tail_bbox(stats: np.ndarray, n: int, run: LeaderRun, med: float):
    """Caja de la tinta que sigue a la corrida en su renglón (el número de
    página), o None si no hay nada a la derecha."""
    y_lo, y_hi = run.cy - 1.3 * med, run.cy + 0.5 * med
    comps = []
    for i in range(1, n):
        x, y, w, h, _ = stats[i]
        cy = y + h / 2
        if x > run.x1 and y_lo <= cy <= y_hi and h >= 0.3 * med:
            comps.append((x, y, x + w, y + h))
    comps.sort()
    edge = run.x1
    box = None
    for c in comps:
        # el primer glifo a la derecha es el número aunque esté lejos (puntos
        # finales tenues que no pasaron el umbral); los siguientes deben ir pegados
        if box is not None and c[0] - edge > 1.5 * med:
            break
        box = c if box is None else (min(box[0], c[0]), min(box[1], c[1]), max(box[2], c[2]), max(box[3], c[3]))
        edge = c[2]
    return box


def erase_box(run: LeaderRun) -> tuple[float, float, float, float]:
    """Franja a borrar: la altura de los puntos, desde el primero hasta el número
    (si lo hay; así caen también los puntos tenues que no pasaron el umbral) o
    hasta el último punto medido."""
    pad = max(2.0, 0.6 * max(run.dot_w, run.dot_h))
    x0, y0, x1, y1 = run.bbox
    if run.tail_bbox is not None:
        x1 = max(x1, run.tail_bbox[0] - max(3.0, 0.5 * run.pitch))
    return (x0 - pad, y0 - pad, x1 + pad, y1 + pad)


def _box_px(box, shape, scale: float) -> tuple[int, int, int, int]:
    x0, y0, x1, y1 = box
    return (
        int(max(0, x0 / scale)),
        int(max(0, y0 / scale)),
        int(min(shape[1], x1 / scale + 1)),
        int(min(shape[0], y1 / scale + 1)),
    )


def _small_ink(ink_crop: np.ndarray, run: LeaderRun, scale: float):
    """Máscara (bool) de la tinta del recorte que pertenece a componentes del
    tamaño de un punto. Nunca borra un componente más alto que un punto: así un
    error de detección no puede llevarse letras (solo puntos y motas)."""
    if ink_crop.size == 0:
        return None
    n, lab, st, _ = cv2.connectedComponentsWithStats((ink_crop > 0).astype(np.uint8), 8)
    lim_h = 2.0 * run.dot_h / scale + 1
    lim_w = 2.5 * max(run.dot_w, run.dot_h) / scale + 1
    keep = np.zeros(n, dtype=bool)
    for i in range(1, n):
        if st[i, 3] <= lim_h and st[i, 2] <= lim_w:
            keep[i] = True
    return keep[lab]


def erase_leaders(gray: np.ndarray, runs: list[LeaderRun], scale: float = 1.0) -> None:
    """Borra (pinta con el fondo) los puntos de ``runs`` en ``gray``, cuyas
    coordenadas son las de ``runs`` divididas por ``scale``."""
    if not runs:
        return
    ink, bg = _polarity(gray)
    for run in runs:
        r = _box_px(erase_box(run), gray.shape, scale)
        sub = _small_ink(ink[r[1] : r[3], r[0] : r[2]], run, scale)
        if sub is not None:
            # se dilata un poco cada punto para llevarse también su borde tenue
            sub = cv2.dilate(sub.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            gray[r[1] : r[3], r[0] : r[2]][sub] = bg


def erase_leaders_mask(mask: np.ndarray, runs: list[LeaderRun], scale: float = 1.0) -> None:
    """Igual que ``erase_leaders`` sobre una máscara binaria (tinta=255)."""
    for run in runs:
        r = _box_px(erase_box(run), mask.shape, scale)
        sub = _small_ink(mask[r[1] : r[3], r[0] : r[2]], run, scale)
        if sub is not None:
            mask[r[1] : r[3], r[0] : r[2]][sub] = 0


def _overlap_x(a0, a1, b0, b1) -> float:
    return max(0.0, min(a1, b1) - max(a0, b0))


def attach_leaders(layout, runs: list[LeaderRun]) -> tuple[int, list]:
    """Asocia cada corrida a la línea de su entrada, quita las palabras residuales
    que caen dentro de la corrida y devuelve (palabras_basura_quitadas,
    regiones_sin_número) — estas últimas son cajas de número de página que el
    OCR no cubrió y deben conservarse como imagen."""
    removed = 0
    missing: list = []
    lines = [ln for b in layout.blocks for ln in b.lines]
    for run in runs:
        band = []
        for ln in lines:
            y0, y1 = ln.bbox[1], ln.bbox[3]
            h = max(1.0, y1 - y0)
            if y0 - 0.2 * h <= run.cy <= y1 + 0.35 * h:
                band.append(ln)
        for ln in band:
            keep = []
            for w in ln.words:
                if _overlap_x(w.x0, w.x1, run.x0, run.x1) >= 0.5 * max(1, w.x1 - w.x0):
                    removed += 1
                else:
                    keep.append(w)
            ln.words = keep
        # palabras del MISMO renglón que la guía (título a la izquierda, número a
        # la derecha), aunque el OCR las haya repartido en líneas distintas: los
        # puntos están en la línea base, dentro del alto de esas palabras
        row_words = []
        for ln in band:
            for w in ln.words:
                h = max(1, w.y1 - w.y0)
                if w.y0 <= run.cy <= w.y1 + 0.3 * h:
                    row_words.append((ln, w))
        best = None
        if row_words:
            counts: dict[int, int] = {}
            for ln, _ in row_words:
                counts[id(ln)] = counts.get(id(ln), 0) + 1
            best = max((ln for ln, _ in row_words if ln.leader is None), key=lambda ln: counts[id(ln)], default=None)
        if best is None:
            free = [ln for ln in band if ln.leader is None]
            best = min(free, key=lambda ln: abs(ln.bbox[3] - run.cy), default=None)
        if best is not None:
            moved = [w for ln, w in row_words if ln is not best]
            for ln, w in row_words:
                if ln is not best:
                    ln.words = [x for x in ln.words if x is not w]
            best.words = sorted([*best.words, *moved], key=lambda w: w.x0)
            if best.words:
                xs0 = [w.x0 for w in best.words]
                ys0 = [w.y0 for w in best.words]
                xs1 = [w.x1 for w in best.words]
                ys1 = [w.y1 for w in best.words]
                best.bbox = (min(xs0), min(ys0), max(xs1), max(ys1))
            best.baseline_px = run.cy + run.dot_h / 2
            if best.kind not in ("body", "title"):
                best.kind = "body"  # una entrada de índice es cuerpo, no nota/pie
            best.leader = run
            run.attached = True
        if run.tail_bbox is not None:
            tx0, ty0, tx1, ty1 = run.tail_bbox
            covered = any(
                _overlap_x(w.x0, w.x1, tx0, tx1) > 0.3 * (tx1 - tx0) and w.y0 <= ty1 and w.y1 >= ty0
                for ln in lines
                for w in ln.words
            )
            if not covered:
                missing.append(run.tail_bbox)
    if sum(1 for r in runs if r.attached) >= TOC_MIN_LEADERS:
        # página de índice: "15. Un Estado..." al pie no es una nota (el
        # clasificador lo toma por una llamada "15. "); las entradas son cuerpo
        for ln in lines:
            if ln.kind == "footnote":
                ln.kind = "body"
                ln.needs_refine = any(w.low_conf for w in ln.words)
    return removed, missing


def clip_to_leaders(boxes: list, runs: list[LeaderRun]) -> list:
    """Recorta cajas (p. ej. palabras conservadas como imagen) para que no se
    metan en una guía: la guía se dibuja con puntos reales y no debe duplicarse."""
    out = []
    for box in boxes:
        x0, y0, x1, y1 = box
        for run in runs:
            if y0 <= run.cy <= y1 and x0 < run.x0 < x1:
                x1 = min(x1, run.x0 - 0.5 * run.pitch)
        if x1 - x0 > 4:
            out.append((x0, y0, x1, y1))
    return out
