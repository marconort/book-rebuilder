"""Módulos 3 y 6 — reconstrucción tipográfica y generación de la página de salida.

Estrategia de colocación geométrica (núcleo de BookRebuilder):
- cada línea OCR se dibuja como texto vectorial real en su posición original:
  x = borde izquierdo de la línea, y = baseline estimada;
- el tamaño del cuerpo es UNO por página: medido con las métricas de tinta de la
  fuente elegida (``fontmatch``) o, si no hay palabras medibles, la mediana
  heurística de la página; un único factor corrige también el resto de líneas
  (notas, títulos) y una calibración global de ancho (clamp [0,90, 1,12]) ajusta
  el borde derecho; solo los títulos se ajustan por anchura (clamp ±30 %);
- las líneas llenas del cuerpo se colocan palabra a palabra re-justificadas;
- los bloques con geometría rota se repliegan dentro de su rectángulo original
  (búsqueda binaria del mayor tamaño que cabe), nunca como texto corrido;
- las figuras se re-embuten como recortes optimizados en su rectángulo original;
- si la confianza es insuficiente, la página se conserva como imagen.
"""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
import pymupdf

from .config import JobConfig
from .figures import classify_figure
from .fonts import FontSet, base14_name
from .image_clean import clean_figure_crop
from .leaders import dot_positions
from .model import Block, FigureRegion, Line, OcrPage, PageLayout, PageResult
from .renderer import PageImage

_WIDTH_FIT_LO = 0.75
_WIDTH_FIT_HI = 1.30
_MIN_FS = 3.0
_MAX_FS = 200.0
_MAX_SPAN_GAP = 1.6
_SIZE_K_LO = 0.75
_SIZE_K_HI = 1.40


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class FontCache:
    """Cachea objetos ``pymupdf.Font`` por archivo y asigna alias para embeber."""

    def __init__(self, fontset: FontSet, headings: FontSet | None = None):
        self.fontset = fontset
        self.headings = headings
        self._fonts: dict[str, pymupdf.Font] = {}
        self._aliases: dict[str, str] = {}
        self._counter = 0

    def _font(self, path: str | None, bold: bool, italic: bool) -> pymupdf.Font:
        if path is None:
            return pymupdf.Font(fontname=base14_name(bold, italic))
        if path not in self._fonts:
            self._fonts[path] = pymupdf.Font(fontfile=path)
        return self._fonts[path]

    def entry(self, file: Path | str | None, bold: bool, italic: bool):
        """Devuelve (font, alias, fontfile) listos para insert_text."""
        file_str = str(file) if file is not None else None
        font = self._font(file_str, bold, italic)
        if file_str is None:
            return font, base14_name(bold, italic), None
        if file_str not in self._aliases:
            self._counter += 1
            self._aliases[file_str] = f"BRF{self._counter}"
        return font, self._aliases[file_str], file_str

    def set_for(self, line: Line, headings: FontSet | None) -> FontSet:
        if line.kind == "title" and headings is not None and headings.regular is not None:
            return headings
        return self.fontset


def _line_font_size(font: pymupdf.Font, text: str, target_w_pt: float, fs0: float) -> float:
    """Ajusta el tamaño para que el ancho de la línea coincida con el original."""
    fs = fs0
    if target_w_pt > 0 and text:
        w = font.text_length(text, fontsize=fs)
        if w > 0:
            fs = fs0 * _clamp(target_w_pt / w, _WIDTH_FIT_LO, _WIDTH_FIT_HI)
    return _clamp(fs, _MIN_FS, _MAX_FS)


_BODY_KINDS = ("body", "footnote", "header", "footer", "page_number")


def _line_spans(words, holes=()):
    """Parte la línea en tramos consecutivos con el mismo estilo (bold, italic),
    usando los flags por palabra (el estilo de línea ya se propagó a las palabras).
    Un hueco (palabra conservada como imagen) también corta el tramo: lo que
    sigue al hueco empieza en su x original y no invade el recorte."""
    spans = []
    prev = None
    for w in words:
        style = (w.bold, w.italic)
        cut = prev is not None and _hole_between(prev, w, holes)
        if spans and spans[-1][0] == style and not cut:
            spans[-1][1].append(w)
        else:
            spans.append((style, [w]))
        prev = w
    return spans


def _hole_between(a, b, holes) -> bool:
    return any(a.x1 <= (h[0] + h[2]) / 2 <= b.x0 for h in holes)


def _word_layout(img: PageImage, line: Line, spans, cache: FontCache, fontset: FontSet, fs: float):
    """Colocación palabra a palabra RE-JUSTIFICADA: distribuye el slack de la
    línea (ancho original - suma de anchos renderizados) en gaps uniformes
    entre palabras, como hacía el componedor original. Así el borde derecho
    queda EXACTO (la última palabra termina en el x1 original) sea cual sea la
    fuente digital, y cada palabra lleva espacio final real (los tokens nunca
    se sueldan en la extracción). Devuelve (widths, gap) o None si la fuente es
    más ancha que la línea original (slack insuficiente) -> colocación de línea."""
    words = [w for _, span_words in spans for w in span_words]
    widths: list[float] = []
    space_w = 0.0
    for (bold, italic), span_words in spans:
        file = fontset.file_for(bold=bold, italic=italic)
        font, _, _ = cache.entry(file, bold, italic)
        space_w = max(space_w, font.text_length(" ", fontsize=fs))
        widths.extend(font.text_length(w.text, fontsize=fs) for w in span_words)
    line_w = (line.bbox[2] - line.bbox[0]) * img.sx
    avail = line_w - sum(widths)
    n = len(words)
    min_gap = max(0.25 * space_w, 0.4)
    if n > 1 and avail >= (n - 1) * min_gap:
        return widths, avail / (n - 1)
    return None


def _place_line(
    page: pymupdf.Page,
    img: PageImage,
    line: Line,
    cache: FontCache,
    placement: str,
    body_fs_pt: float = 0.0,
    justify_right_px: float = 0.0,
    size_k: float = 1.0,
    holes: list | None = None,
    leader_col_pt: float | None = None,
) -> None:
    """Dibuja una línea como texto vectorial en su posición original.

    El texto del cuerpo usa el tamaño cuantizado de la página (mediana) para
    evitar ruido de tamaño línea a línea; los títulos sí ajustan por anchura.
    Cada tramo (span) con estilo propio (negrita/cursiva) se dibuja en la x de
    su primera palabra, lo que conserva las cursivas/negritas incrustadas.
    Las líneas de cuerpo "llenas" (su x1 llega al borde derecho común) se colocan
    palabra a palabra RE-JUSTIFICADAS (_word_layout): el slack de la línea se
    distribuye en gaps uniformes, así el borde derecho queda exacto con
    cualquier fuente digital y cada palabra lleva espacio final real (los
    tokens nunca se sueldan en la extracción). Si la fuente es más ancha que la
    línea original, se usa la colocación de línea completa con espacios reales.
    ``size_k`` corrige el sesgo del tamaño heurístico (``line.font_px``) de las
    líneas que no usan el tamaño de cuerpo (notas, títulos): es el cociente entre
    el tamaño de cuerpo medido por métrica y el heurístico de la página.
    """
    words = line.words
    if line.leader is None and (not words or not "".join(w.text for w in words).strip()):
        return
    if not words:
        _draw_dots(page, img, line.leader, cache, cache.fontset, body_fs_pt, None, None, None)
        return
    fontset = cache.set_for(line, cache.headings)
    base_pt = img.y_pt(line.baseline_px)
    if line.kind == "footnote" and body_fs_pt > 0:
        # la nota al pie usa su propio tamaño estimado (más pequeña que el cuerpo)
        fs = _clamp(line.font_px * size_k * img.sy, 0.6 * body_fs_pt, body_fs_pt)
    elif line.kind in _BODY_KINDS and body_fs_pt > 0:
        fs = body_fs_pt
    else:
        fs = line.font_px * size_k * img.sy
        if line.kind == "title":
            font0 = (
                pymupdf.Font(fontfile=str(fontset.file_for()))
                if fontset.file_for()
                else pymupdf.Font(fontname=base14_name())
            )
            fs = _line_font_size(font0, line.text, (line.bbox[2] - line.bbox[0]) * img.sx, fs)
    holes = holes or []
    if line.leader is not None:
        _place_leader_line(page, img, line, cache, fontset, fs, base_pt, holes, leader_col_pt)
        return
    spans = _line_spans(words, holes)
    word_fit = None
    if (
        not holes
        and placement != "block"
        and line.kind in _BODY_KINDS
        and justify_right_px > 0
        and len(words) >= 4
        and line.bbox[2] >= justify_right_px - 0.02 * img.w
    ):
        word_fit = _word_layout(img, line, spans, cache, fontset, fs)
    if word_fit is not None:
        widths, gap = word_fit
        x = img.x_pt(line.bbox[0])
        i = 0
        for (bold, italic), span_words in spans:
            file = fontset.file_for(bold=bold, italic=italic)
            font, alias, fontfile = cache.entry(file, bold, italic)
            for w in span_words:
                page.insert_text(
                    (x, base_pt),
                    w.text + " ",
                    fontname=alias,
                    fontfile=fontfile,
                    fontsize=fs,
                    color=(0, 0, 0),
                )
                x += widths[i] + gap
                i += 1
        return
    prev_end = None
    for span_idx, ((bold, italic), span_words) in enumerate(spans):
        file = fontset.file_for(bold=bold, italic=italic)
        font, alias, fontfile = cache.entry(file, bold, italic)
        text = " ".join(w.text for w in span_words)
        x = img.x_pt(span_words[0].x0)
        space_w = font.text_length(" ", fontsize=fs)
        after_hole = span_idx > 0 and _hole_between(spans[span_idx - 1][1][-1], span_words[0], holes)
        if after_hole and prev_end is not None:
            x = max(x, prev_end + space_w)  # tras un recorte: su x original, sin pisar
        elif (
            span_idx > 0 and prev_end is not None and (x < prev_end + space_w or x > prev_end + _MAX_SPAN_GAP * space_w)
        ):
            # el tramo sigue al anterior con un espacio normal: si la fuente
            # digital es más ancha (versalitas) se solaparían, y si es más
            # estrecha quedaría un hueco que la extracción parte en otra
            # línea ('18 La doctrina del' / 'shock')
            x = prev_end + space_w
        # sin espacio literal al inicio del tramo: el hueco de un espacio ya
        # lo convierte la extracción en un espacio; con los dos salían dobles
        # espacios ('del  shock') al unir tramos
        prev_end = x + font.text_length(text, fontsize=fs)
        page.insert_text(
            (x, base_pt),
            text,
            fontname=alias,
            fontfile=fontfile,
            fontsize=fs,
            color=(0, 0, 0),
        )


def _draw_dots(page, img: PageImage, run, cache: FontCache, fontset: FontSet, fs: float, base_pt, left_pt, right_pt):
    """Dibuja la guía como puntos ``.`` REALES (texto) en las posiciones medidas,
    prolongada con el mismo paso hasta ``left_pt`` (fin del título) y
    ``right_pt`` (inicio del número). Devuelve el nº de puntos dibujados."""
    if fs <= 0:
        fs = max(6.0, run.dot_h * 4.0 * img.sy)
    font, alias, fontfile = cache.entry(fontset.file_for(), False, False)
    dot_w = font.text_length(".", fontsize=fs)
    # R10b: el paso nunca puede ser menor que el ancho del punto: si el tamaño
    # de la fuente crece (o el escaneo comprime el paso medido), los puntos
    # se solapaban y la guía parecía una mancha irregular.
    pitch = max(run.pitch * img.sx, dot_w * 1.1)
    xs = [img.x_pt(x) for x in dot_positions(run)]
    lo = left_pt + 0.6 * pitch if left_pt is not None else None
    hi = right_pt - 0.6 * pitch if right_pt is not None else None
    if lo is not None:
        while xs and xs[0] - pitch >= lo:
            xs.insert(0, xs[0] - pitch)
        xs = [x for x in xs if x - dot_w / 2 >= left_pt + 0.45 * pitch]
    if hi is not None:
        while xs and xs[-1] + pitch <= hi:
            xs.append(xs[-1] + pitch)
        xs = [x for x in xs if x + dot_w / 2 <= right_pt - 0.45 * pitch]
    if base_pt is None:
        base_pt = img.y_pt(run.cy + run.dot_h / 2)
    for x in xs:
        page.insert_text((x - dot_w / 2, base_pt), ".", fontname=alias, fontfile=fontfile, fontsize=fs, color=(0, 0, 0))
    return len(xs)


def _leader_number_col_pt(layout, img: PageImage) -> float | None:
    """R10c: borde derecho común (modal) de los números de las entradas de
    índice de la página. En un libro, todos los números de página del índice
    forman UNA columna a la derecha; los x1 medidos vibran ±2 pt por el ruido
    del escaneo (Klein 86 dpi: 667,6-672,4). Solo si una mayoría clara de
    números coincide (cúlster de 2 pt con >= 3 miembros) se devuelve la columna."""
    xs = []
    for block in layout.blocks:
        for ln in block.lines:
            if ln.leader is not None and ln.words and ln.words[-1].text.strip().isdigit():
                xs.append(img.x_pt(ln.words[-1].x1))
    if len(xs) < 3:
        return None
    xs.sort()
    best_x = None
    best_n = 0
    i = 0
    while i < len(xs):
        j = i
        while j < len(xs) and xs[j] - xs[i] <= 2.0:
            j += 1
        if j - i > best_n:
            best_n = j - i
            best_x = sum(xs[i:j]) / (j - i)
        i = j
    return best_x if best_n >= 3 else None


def _place_leader_line(
    page,
    img: PageImage,
    line: Line,
    cache: FontCache,
    fontset: FontSet,
    fs: float,
    base_pt,
    holes=(),
    leader_col_pt: float | None = None,
):
    """Entrada de índice (D14): título donde estaba, guía de puntos reales y
    número anclado a su borde derecho original (los números de un índice van
    alineados a la derecha). Nunca se re-justifica: estirar los huecos movería
    el título y el número. Orden de dibujo = orden de lectura, así la extracción
    da ``título . . . N``."""
    run = line.leader
    mid = (run.x0 + run.x1) / 2
    pre = [w for w in line.words if w.cx < mid]
    post = [w for w in line.words if w.cx >= mid]
    left_pt = None
    for (bold, italic), span_words in _line_spans(pre, holes):
        file = fontset.file_for(bold=bold, italic=italic)
        font, alias, fontfile = cache.entry(file, bold, italic)
        text = " ".join(w.text for w in span_words)
        x = img.x_pt(span_words[0].x0)
        if left_pt is not None:
            x = max(x, left_pt + font.text_length(" ", fontsize=fs))
        page.insert_text((x, base_pt), text, fontname=alias, fontfile=fontfile, fontsize=fs, color=(0, 0, 0))
        left_pt = x + font.text_length(text, fontsize=fs)
    placed_post = []
    for (bold, italic), span_words in _line_spans(post):
        file = fontset.file_for(bold=bold, italic=italic)
        font, alias, fontfile = cache.entry(file, bold, italic)
        text = " ".join(w.text for w in span_words)
        x = img.x_pt(span_words[-1].x1) - font.text_length(text, fontsize=fs)
        placed_post.append((x, text, alias, fontfile))
    # R10c: el último span (el número) se ancla a la columna derecha común de la
    # página si su borde medido está cerca de ella (nunca se arrastra un número
    # que el escaneo dejó lejos de la columna).
    if leader_col_pt is not None and placed_post and placed_post[-1][1].strip().isdigit():
        x, text, alias, fontfile = placed_post[-1]
        width = cache.entry(fontset.file_for(), False, False)[0].text_length(text, fontsize=fs)
        if abs((x + width) - leader_col_pt) <= 6.0:
            placed_post[-1] = (leader_col_pt - width, text, alias, fontfile)
    # una palabra conservada como imagen antes de la guía: los puntos empiezan
    # después del recorte, no encima ('«el segundo [tsunami»] . . .')
    for h in holes:
        if (h[0] + h[2]) / 2 < mid:
            hx = img.x_pt(h[2])
            left_pt = hx if left_pt is None else max(left_pt, hx)
    right_pt = placed_post[0][0] if placed_post else None
    if right_pt is None and run.tail_bbox is not None:
        right_pt = img.x_pt(run.tail_bbox[0])  # número conservado como imagen
    _draw_dots(page, img, run, cache, fontset, fs, base_pt, left_pt, right_pt)
    for x, text, alias, fontfile in placed_post:
        page.insert_text((x, base_pt), text, fontname=alias, fontfile=fontfile, fontsize=fs, color=(0, 0, 0))


def _wrap_height(font: pymupdf.Font, text: str, width_pt: float, fs: float, lineheight: float) -> float:
    """Altura simulada del texto envuelto a ``width_pt`` con la fuente dada."""
    space_w = font.text_length(" ", fontsize=fs)
    lines = 1
    cur = 0.0
    for word in text.split():
        ww = font.text_length(word, fontsize=fs)
        if ww > width_pt:
            return float("inf")
        add = ww if cur == 0 else cur + space_w + ww
        if add > width_pt and cur > 0:
            lines += 1
            cur = ww
        else:
            cur = add
    return lines * fs * lineheight


def _fit_block_font(font: pymupdf.Font, text: str, width_pt: float, height_pt: float, lineheight: float) -> float:
    """Búsqueda binaria del mayor tamaño de fuente cuyo texto cabe en el rectángulo."""
    lo, hi = 3.0, 72.0
    for _ in range(16):
        mid = (lo + hi) / 2
        if _wrap_height(font, text, width_pt, mid, lineheight) <= height_pt:
            lo = mid
        else:
            hi = mid
    return lo


def _place_block_reflow(
    page: pymupdf.Page,
    img: PageImage,
    block: Block,
    cache: FontCache,
) -> bool:
    """Repliegue de secours: el texto del bloque se envuelve dentro de su rectángulo.

    Devuelve False si insert_textbox no consiguió dibujar nada (retorno < 0:
    la simulación de _wrap_height no coincide con el ajuste real del motor y el
    texto no cabe): se reintenta reduciendo el tamaño; si aun así no cabe, el
    llamador debe colocar las líneas una a una."""
    text = " ".join(ln.text for ln in block.lines)
    if not text.strip():
        return True
    fontset = cache.fontset
    file = fontset.file_for(bold=block.bold)
    font, alias, fontfile = cache.entry(file, block.bold, False)
    rect = img.rect_pt(block.bbox)
    rect = pymupdf.Rect(rect.x0 - 1, rect.y0 - 0.5, rect.x1 + 1, rect.y1)
    tops = sorted(ln.bbox[1] for ln in block.lines)
    heights = [ln.bbox[3] - ln.bbox[1] for ln in block.lines]
    med_h = max(1.0, float(np.median(heights))) if heights else 10.0
    gaps = [tops[i + 1] - tops[i] for i in range(len(tops) - 1) if tops[i + 1] - tops[i] > 0]
    leading = float(np.median(gaps)) if gaps else med_h * 1.45
    lineheight = _clamp(leading / med_h, 1.1, 1.7)
    fs = _fit_block_font(font, text, rect.width, rect.height, lineheight)
    align = pymupdf.TEXT_ALIGN_JUSTIFY if len(block.lines) > 1 else pymupdf.TEXT_ALIGN_LEFT
    rc = page.insert_textbox(
        rect, text, fontname=alias, fontfile=fontfile, fontsize=fs, align=align, lineheight=lineheight, color=(0, 0, 0)
    )
    if rc >= 0:
        return True
    for _ in range(12):
        fs = max(_MIN_FS, fs * 0.85)
        rc = page.insert_textbox(
            rect,
            text,
            fontname=alias,
            fontfile=fontfile,
            fontsize=fs,
            align=align,
            lineheight=lineheight,
            color=(0, 0, 0),
        )
        if rc >= 0:
            return True
    return False


def _calibrate_body_width(img: PageImage, layout: PageLayout, cache: FontCache, body_fs_pt: float) -> float:
    """Un ÚNICO factor de escala de ancho por página: la mediana de
    (ancho original de la línea / ancho renderizado con la fuente digital) en
    líneas de cuerpo con >= 4 palabras, clamp [0,90, 1,12]. Así las líneas
    completas terminan en el borde derecho original aunque la fuente elegida sea
    algo más ancha o estrecha que la del escaneo, SIN ruido de tamaño línea a
    línea (un solo escalar por página, no un ajuste por línea como el D9)."""
    fontset = cache.fontset
    file = fontset.file_for()
    font, _, _ = cache.entry(file, False, False)
    ratios: list[float] = []
    for b in layout.blocks:
        for ln in b.lines:
            if ln.kind != "body" or len(ln.words) < 4:
                continue
            text = " ".join(w.text for w in ln.words)
            w_pt = font.text_length(text, fontsize=body_fs_pt)
            target = (ln.bbox[2] - ln.bbox[0]) * img.sx
            if w_pt > 0 and target > 0:
                ratios.append(target / w_pt)
    if not ratios:
        return body_fs_pt
    return body_fs_pt * _clamp(float(np.median(ratios)), 0.90, 1.12)


def _line_has_broken_geometry(line: Line) -> bool:
    if len(line.words) < 2:
        return False
    h = max(1.0, line.bbox[3] - line.bbox[1])
    return any(w.x0 - line.words[i - 1].x1 > 4 * h for i, w in enumerate(line.words) if i > 0)


def _block_mostly_inside_figure(block: Block, fig_rects) -> bool:
    x0, y0, x1, y1 = block.bbox
    area = max(1.0, (x1 - x0) * (y1 - y0))
    for fx0, fy0, fx1, fy1 in fig_rects:
        ix = max(0.0, min(x1, fx1) - max(x0, fx0))
        iy = max(0.0, min(y1, fy1) - max(y0, fy0))
        if (ix * iy) / area > 0.6:
            return True
    return False


def _embed_figures(
    page: pymupdf.Page,
    img: PageImage,
    figures: list[FigureRegion],
    image_quality: int,
    conservative: bool = False,
) -> int:
    """Re-embute cada figura como recorte optimizado en su posición original.

    Reglas de seguridad: nunca se emite una imagen mayoritariamente negra
    (eso sería una mancha); en modo conservador las regiones sólidas/dudosas
    se conservan como el recorte original en JPEG, sin procesar.
    """
    color = img.color()
    h, w = color.shape[:2]
    kept = 0
    for fig in figures:
        x0, y0, x1, y1 = (int(v) for v in fig.bbox)
        x0, y0 = max(0, x0 - 2), max(0, y0 - 2)
        x1, y1 = min(w, x1 + 2), min(h, y1 + 2)
        crop = color[y0:y1, x0:x1]
        if crop.size == 0:
            continue
        kind = classify_figure(color, fig.bbox)
        fig.kind = kind
        if kind == "photo":
            ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
            if not ok:
                continue
        else:
            cleaned = clean_figure_crop(crop)
            dark_frac = float((cleaned < 60).mean()) if cleaned.size else 1.0
            if dark_frac > 0.5:
                if not conservative:
                    continue
                ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
                if not ok:
                    continue
            else:
                ok, buf = cv2.imencode(".png", cleaned, [cv2.IMWRITE_PNG_COMPRESSION, 9])
                if not ok:
                    continue
        rect = img.rect_pt(fig.bbox)
        page.insert_image(rect, stream=buf.tobytes())
        kept += 1
    return kept


_ART_IMAGE_MAX_W = 2200


def insert_art_image(page: pymupdf.Page, img: PageImage, image_quality: int) -> None:
    """Conserva una portada/página plena de arte como imagen re-optimizada (D15).

    Recodifica la imagen nativa a JPEG con la calidad de trabajo (con downsample
    si supera ``_ART_IMAGE_MAX_W`` de ancho) en vez de reutilizar los bytes
    originales: la fidelidad visual se mantiene y el peso baja (p. ej. un PNG de
    portada de 1 MB queda en decenas de KB). Si la imagen nativa no se puede
    decodificar, recae en ``insert_fallback_image``.
    """
    if img.raw_bytes is not None:
        arr = cv2.imdecode(np.frombuffer(img.raw_bytes, np.uint8), cv2.IMREAD_COLOR)
        if arr is not None:
            h, w = arr.shape[:2]
            if w > _ART_IMAGE_MAX_W:
                arr = cv2.resize(
                    arr, (_ART_IMAGE_MAX_W, max(1, int(h * _ART_IMAGE_MAX_W / w))), interpolation=cv2.INTER_AREA
                )
            ok, buf = cv2.imencode(".jpg", arr, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
            if ok:
                page.insert_image(page.rect, stream=buf.tobytes())
                return
    insert_fallback_image(page, img, image_quality)


def insert_fallback_image(page: pymupdf.Page, img: PageImage, image_quality: int) -> None:
    """Conserva la página completa como imagen (página problemática).

    Los bytes nativos JPEG se incrustan tal cual (fidelidad); los PNG o muy
    grandes (más de 200 KB) se re-codifican a JPEG con la calidad de trabajo y
    solo si quedan más pequeños (medido: la portada del Klein entraba como PNG
    de 1 MB sin comprimir por la vía de confianza baja — R11b)."""
    raw = img.raw_bytes
    if raw is not None and (raw[:8] == b"\x89PNG\r\n\x1a\n" or len(raw) > 200_000):
        arr = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if arr is not None:
            ok, buf = cv2.imencode(".jpg", arr, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
            if ok and len(buf.tobytes()) < len(raw):
                page.insert_image(page.rect, stream=buf.tobytes())
                return
    if raw is not None:
        page.insert_image(page.rect, stream=raw)
        return
    color = img.color()
    ok, buf = cv2.imencode(".jpg", color, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
    if ok:
        page.insert_image(page.rect, stream=buf.tobytes())
    else:
        ok_png, buf_png = cv2.imencode(".png", color)
        if ok_png:
            page.insert_image(page.rect, stream=buf_png.tobytes())


def new_output_page(out_doc: pymupdf.Document, src_page: pymupdf.Page) -> pymupdf.Page:
    """Crea una página de salida con exactamente las dimensiones y rotación originales."""
    page = out_doc.new_page(width=src_page.mediabox.width, height=src_page.mediabox.height)
    if src_page.rotation:
        page.set_rotation(src_page.rotation)
    return page


def _line_holes(line: Line, regions) -> list:
    """Regiones conservadas como imagen que caen en el renglón de la línea sin
    cubrir sus palabras (palabras ilegibles recortadas): huecos a respetar."""
    if not regions or not line.words:
        return []
    y0, y1 = line.bbox[1], line.bbox[3]
    h = max(1.0, y1 - y0)
    return [
        r
        for r in regions
        if y0 - 0.3 * h <= (r[1] + r[3]) / 2 <= y1 + 0.3 * h
        and r[0] < line.bbox[2] + 2 * h
        and r[2] > line.bbox[0] - 2 * h
    ]


def _in_fallback(line: Line, regions) -> bool:
    """True si la línea está conservada como imagen: sus PALABRAS quedan cubiertas
    (más de la mitad de su área) por las regiones de fallback. Antes bastaba con
    que la caja de la línea rozase una región, y una palabra ilegible conservada
    como imagen se llevaba consigo el resto de la línea."""
    if not line.words:
        x0, y0, x1, y1 = line.bbox
        return any(min(x1, r[2]) > max(x0, r[0]) and min(y1, r[3]) > max(y0, r[1]) for r in regions)
    total = 0.0
    covered = 0.0
    for w in line.words:
        area = max(1.0, float((w.x1 - w.x0) * (w.y1 - w.y0)))
        total += area
        best = 0.0
        for rx0, ry0, rx1, ry1 in regions:
            ix = max(0.0, min(w.x1, rx1) - max(w.x0, rx0))
            iy = max(0.0, min(w.y1, ry1) - max(w.y0, ry0))
            best = max(best, ix * iy)
        covered += min(best, area)
    return covered > 0.5 * total


def _embed_fallback_regions(page: pymupdf.Page, img: PageImage, regions, image_quality: int) -> int:
    """Embute como imagen los recortes de regiones que no se han podido reconstruir
    como texto fiable (cabeceras/notes muy dañadas): se conserva la información."""
    color = img.color()
    h, w = color.shape[:2]
    kept = 0
    for r in regions:
        x0, y0, x1, y1 = (int(v) for v in r)
        x0, y0 = max(0, x0 - 2), max(0, y0 - 2)
        x1, y1 = min(w, x1 + 2), min(h, y1 + 2)
        crop = color[y0:y1, x0:x1]
        if crop.size == 0:
            continue
        ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, int(image_quality)])
        if not ok:
            continue
        page.insert_image(img.rect_pt(r), stream=buf.tobytes())
        kept += 1
    return kept


def rebuild_page(
    out_doc: pymupdf.Document,
    src_page: pymupdf.Page,
    img: PageImage,
    layout: PageLayout,
    figures: list[FigureRegion],
    cache: FontCache,
    cfg: JobConfig,
    ocr: OcrPage,
    fallback_regions: list | None = None,
    body_size_pt: float | None = None,
) -> PageResult:
    """Reconstruye una página: texto vectorial en posiciones originales + figuras.

    ``fallback_regions`` son rectángulos (px) de líneas/regiones cuyo OCR no es
    fiable: se embeben como imagen en lugar de texto. ``body_size_pt`` es el
    tamaño de cuerpo medido por métrica de tinta con la fuente en uso
    (``fontmatch.estimate_size_px``); si se da, sustituye al heurístico y el
    mismo factor (clamp [0,75, 1,40]) corrige notas y títulos.
    """
    page = new_output_page(out_doc, src_page)
    fig_rects = [f.bbox for f in figures]
    n_figures = (
        _embed_figures(page, img, figures, cfg.image_quality, conservative=(cfg.mode == "conservative"))
        if cfg.keep_figures
        else 0
    )
    fallback_regions = fallback_regions or []
    n_fallback = _embed_fallback_regions(page, img, fallback_regions, cfg.image_quality) if fallback_regions else 0

    for rule in layout.rules:
        page.draw_rect(img.rect_pt(rule.bbox), color=None, fill=(0, 0, 0))

    body_fs_pt = layout.body_font_px * img.sy if layout.body_font_px > 0 else 0.0
    size_k = 1.0
    if body_size_pt and body_fs_pt > 0:
        size_k = _clamp(body_size_pt / body_fs_pt, _SIZE_K_LO, _SIZE_K_HI)
        body_fs_pt *= size_k
    if body_fs_pt > 0:
        body_fs_pt = _calibrate_body_width(img, layout, cache, body_fs_pt)
    # borde derecho común del cuerpo (percentil 90 de los x1 de líneas con >= 5 palabras):
    # las líneas que llegan ahí están justificadas en el original
    x1s = [ln.bbox[2] for b in layout.blocks for ln in b.lines if ln.kind in _BODY_KINDS and len(ln.words) >= 5]
    justify_right_px = float(np.percentile(x1s, 90)) if x1s else 0.0
    leader_col_pt = _leader_number_col_pt(layout, img)
    n_lines = 0
    for block in layout.blocks:
        if _block_mostly_inside_figure(block, fig_rects):
            continue
        reflow = (cfg.placement == "block" or any(_line_has_broken_geometry(ln) for ln in block.lines)) and not any(
            ln.leader is not None for ln in block.lines
        )
        if reflow:
            if not _place_block_reflow(page, img, block, cache):
                for line in block.lines:
                    if line.kind != "rule" and not _in_fallback(line, fallback_regions):
                        _place_line(
                            page,
                            img,
                            line,
                            cache,
                            cfg.placement,
                            body_fs_pt=body_fs_pt,
                            justify_right_px=justify_right_px,
                            size_k=size_k,
                            holes=_line_holes(line, fallback_regions),
                            leader_col_pt=leader_col_pt,
                        )
            n_lines += len(block.lines)
        else:
            for line in block.lines:
                if line.kind == "rule":
                    page.draw_rect(img.rect_pt(line.bbox), color=None, fill=(0, 0, 0))
                elif _in_fallback(line, fallback_regions):
                    pass
                else:
                    _place_line(
                        page,
                        img,
                        line,
                        cache,
                        cfg.placement,
                        body_fs_pt=body_fs_pt,
                        justify_right_px=justify_right_px,
                        size_k=size_k,
                        holes=_line_holes(line, fallback_regions),
                        leader_col_pt=leader_col_pt,
                    )
                n_lines += 1
    # guías que no se pudieron asociar a ninguna línea: se dibujan solas
    for run in img.leaders:
        if not run.attached:
            _draw_dots(page, img, run, cache, cache.fontset, body_fs_pt, None, None, None)

    return PageResult(
        index=src_page.number,
        action="rebuilt",
        words=len(ocr.words),
        mean_conf=ocr.mean_conf,
        low_conf_ratio=sum(1 for w in ocr.words if w.conf < cfg.min_word_conf) / max(1, len(ocr.words)),
        figures=n_figures + n_fallback,
        lines=n_lines,
    )
