"""Pipeline del motor — compartido por CLI y GUI.

Orquesta por página: análisis -> imagen -> limpieza -> OCR (en paralelo con
prefetch) -> layout -> figuras -> evaluación de calidad -> reconstrucción o
conservación como imagen -> escritura del PDF de salida. El archivo original
nunca se modifica: la salida se escribe en un temporal y se mueve al destino.
"""

from __future__ import annotations

import contextlib
import os
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from . import lexicon
from .config import JobConfig
from .docmodel import build_document_model
from .figures import detect_figures
from .fontmatch import (
    FontSelector,
    WordSample,
    estimate_size_px,
    ink_mask,
    ink_metrics_for,
    samples_from_lines,
)
from .headers import MAX_SAMPLES, MIN_SAMPLES, apply_header_model, build_header_model
from .image_clean import clean_image
from .layout import (
    _PAGE_NUMBER_RE,
    LOW_CONF_FLOOR,
    _bbox_of,
    _estimate_baseline,
    build_layout,
    group_lines,
    is_suspicious_word,
)
from .leaders import attach_leaders, clip_to_leaders, detect_leaders, erase_leaders, erase_leaders_mask
from .model import Block, FigureRegion, Line, OcrPage, PageLayout, PageResult, RawWord, Report
from .ocr import get_engine
from .pdf_analyzer import analyze_document, layer_quality, ocr_from_pdf_layer
from .quality import evaluate_page, is_full_art_page
from .rebuild import FontCache, _in_fallback, insert_art_image, insert_fallback_image, new_output_page, rebuild_page
from .renderer import PageImage, render_page
from .unclaimed import unclaimed_text_regions


def _progress(progress_cb, phase: str, current: int, total: int, message: str) -> None:
    if progress_cb is not None:
        progress_cb(phase, current, total, message)


def _mean_conf(words) -> float:
    return sum(w.conf for w in words) / len(words) if words else 0.0


_LAYER_MIN_WORDS_AUTO = 30


def _layer_ocr_for(src, index: int, info, work: PageImage, cfg: JobConfig):
    """OcrPage de la capa OCR invisible existente (p. ej. ocrmypdf) si conviene
    reutilizarla según ``cfg.reuse_ocr_layer``: 'always' reutiliza cualquier capa
    con >= 10 palabras; 'auto' solo si tiene >= 30 palabras (una capa densa y
    fiable); 'never' no reutiliza. Así no se re-OCRea una imagen que ya trae un
    buen OCR con coordenadas (p. ej. 'Mandela' no pasa a 'Mandcla')."""
    if cfg.reuse_ocr_layer == "never" or not info.has_ocr_layer:
        return None
    if work.leaders:
        # página de índice: la capa trae las guías de puntos leídas como letras
        # (D14) y pierde títulos/números; se re-OCRea la imagen sin guías
        return None
    layer = ocr_from_pdf_layer(src[index], work)
    if layer is None:
        return None
    min_words = 10 if cfg.reuse_ocr_layer == "always" else _LAYER_MIN_WORDS_AUTO
    if len(layer.words) < min_words:
        return None
    if layer_quality(layer.words) < cfg.ocr_layer_min_quality:
        return None  # capa deficiente: se re-OCRea la imagen con el motor elegido
    return layer


def _resolve_ocr(source, src, index: int, info, work: PageImage, cfg: JobConfig) -> OcrPage:
    """Resuelve el OcrPage de una página: si ``source`` ya es un OcrPage (capa
    reutilizada, ya calculado en submit) se usa tal cual; si es un future, se
    comprueba antes si conviene la capa existente y, si no, se espera el OCR."""
    if isinstance(source, OcrPage):
        return source
    layer = _layer_ocr_for(src, index, info, work, cfg)
    if layer is not None:
        return layer
    return source.result()


def _refine_region(engine, gray: np.ndarray, bbox, language: str, scale: int, psm: int, min_conf: float):
    """Re-OCR de un recorte (bbox en píxeles de ``gray``) reescalado ``scale``x.

    Devuelve la lista de palabras con coordenadas trasladadas al marco de
    ``gray``, o None si el motor no produjo nada.
    """
    x0, y0, x1, y1 = (int(v) for v in bbox)
    pad = 4
    x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
    x1, y1 = min(gray.shape[1], x1 + pad), min(gray.shape[0], y1 + pad)
    crop = gray[y0:y1, x0:x1]
    if crop.size == 0:
        return None
    big = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    try:
        res = engine.run(big, language, psm=psm)
    except Exception:
        return None
    words = [
        RawWord(
            text=w.text,
            x0=x0 + int(round(w.x0 / scale)),
            y0=y0 + int(round(w.y0 / scale)),
            x1=x0 + int(round(w.x1 / scale)),
            y1=y0 + int(round(w.y1 / scale)),
            conf=w.conf,
            low_conf=w.conf < min_conf,
        )
        for w in res.words
        if w.text.strip()
    ]
    return words or None


def _refine_line(engine, gray, line: Line, language: str, min_conf: float):
    """Re-OCR de una línea completa a 3x (psm 7) y re-OCRa las palabras con glifos
    sospechosos. Devuelve (ok, fallback) donde fallback indica que la región debe
    conservarse como imagen."""
    old_text = line.text
    new_words = _refine_region(engine, gray, line.bbox, language, scale=3, psm=7, min_conf=min_conf)
    if new_words and _mean_conf(new_words) > _mean_conf(line.words) and _mean_conf(new_words) >= min_conf:
        line.words = new_words
        line.bbox = _bbox_of(new_words)
        line.baseline_px = _estimate_baseline(new_words, line.bbox)
        line.needs_refine = False
    for w in line.words:
        if is_suspicious_word(w.text) and not w.low_conf:
            fixed = _refine_region(engine, gray, (w.x0, w.y0, w.x1, w.y1), language, scale=4, psm=8, min_conf=min_conf)
            if fixed and len(fixed) == 1 and fixed[0].conf > w.conf and not is_suspicious_word(fixed[0].text):
                w.text, w.conf = fixed[0].text, fixed[0].conf
    if line.needs_refine and line.kind in ("header", "footer", "page_number", "footnote"):
        low_ratio = sum(1 for w in line.words if w.low_conf) / max(1, len(line.words))
        if low_ratio > 0.3:
            return False, True
        if line.kind == "page_number" and not _PAGE_NUMBER_RE.match(line.text.strip()):
            return False, True
        if (
            line.kind in ("header", "footer")
            and any(ch.isdigit() for ch in old_text)
            and not any(ch.isdigit() for ch in line.text)
        ):
            return False, True
        if _mean_conf([w for w in line.words if not w.low_conf]) < min_conf:
            return False, True
    return not line.needs_refine, False


def _prepare_page(src, index: int, cfg: JobConfig):
    """Renderiza y limpia una página a resolución nativa y prepara la imagen de OCR
    reescalada a ``cfg.ocr_dpi``. Devuelve (work, binary_native, scale, gray_ocr)."""
    img = render_page(src, index, dpi=cfg.dpi)
    cleaned = clean_image(img.img)
    scale = max(1.0, cfg.ocr_dpi / img.dpi) if img.dpi > 0 else 1.0
    if scale > 1.0:
        h, w = cleaned.gray.shape
        size = (int(w * scale), int(h * scale))
        gray_ocr = cv2.resize(cleaned.gray, size, interpolation=cv2.INTER_CUBIC)
        color_ocr = cv2.resize(cleaned.color, size, interpolation=cv2.INTER_CUBIC)
    else:
        gray_ocr = cleaned.gray
        color_ocr = cleaned.color
    work = PageImage(
        img=color_ocr,
        sx=img.sx / scale,
        sy=img.sy / scale,
        ox=img.ox,
        oy=img.oy,
        dpi=img.dpi * scale,
        source=f"{img.source}+ocr{int(img.dpi * scale)}",
        raw_bytes=img.raw_bytes,
    )
    leaders = detect_leaders(gray_ocr)
    if leaders:
        gray_ocr = gray_ocr.copy()
        erase_leaders(gray_ocr, leaders)
        binary = cleaned.binary.copy()
        erase_leaders_mask(binary, leaders, scale=scale)
    else:
        binary = cleaned.binary
    work.leaders = leaders
    work.pack()
    return work, binary, scale, gray_ocr


class FontSamples:
    """Palabras medibles de la pre-pasada para elegir fuente y tamaño (fontmatch)."""

    def __init__(self) -> None:
        self.body: list[WordSample] = []
        self.titles: list[WordSample] = []
        self.texts: list[str] = []
        self.per_page: list[tuple[list[WordSample], float]] = []


def _sample_document_model(pool, src, infos, selected, cfg: JobConfig, engine, pending: dict):
    """Pre-pasada (Tarea 5): OCR completo de hasta MAX_SAMPLES páginas elegidas
    uniformemente —cuyos resultados quedan cacheados en ``pending`` para el bucle
    principal, sin re-OCR— y construcción del modelo del documento: plantillas de
    cabecera por paridad + folios, tamaño de cuerpo GLOBAL y caja de texto común.
    Devuelve (modelo o None si hay menos de MIN_SAMPLES páginas, FontSamples):
    las palabras medibles se recogen aunque haya pocas páginas (la elección de
    fuente se hace ANTES de reconstruir la primera página, para que todo el libro
    use la misma familia). Las palabras de una capa OCR reutilizada (pdf-layer)
    se re-miden sobre la imagen porque sus cajas no son de tinta."""
    font_samples = FontSamples()
    candidates = [
        p - 1
        for p in sorted(selected)
        if 1 <= p <= len(infos) and not infos[p - 1].has_digital_text and not infos[p - 1].is_blank
    ]
    if not candidates:
        return None, font_samples, None
    if len(candidates) > MAX_SAMPLES:
        step = len(candidates) / MAX_SAMPLES
        sample = sorted({candidates[int(k * step)] for k in range(MAX_SAMPLES)})
    else:
        sample = candidates
    for i in sample:
        if i not in pending:
            work, binary_native, scale, gray_ocr = _prepare_page(src, i, cfg)
            layer = _layer_ocr_for(src, i, infos[i], work, cfg)
            source = layer if layer is not None else pool.submit(engine.run, gray_ocr, cfg.language)
            pending[i] = (infos[i], work, binary_native, scale, source)
    samples: list[dict] = []
    for i in sample:
        try:
            _, work, binary_native, scale, source = pending[i]
            ocr = _resolve_ocr(source, src, i, infos[i], work, cfg)
        except Exception:
            continue
        if scale > 1.0:
            binary_ocr = cv2.resize(binary_native, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        else:
            binary_ocr = binary_native
        layout = build_layout(
            ocr,
            binary_ocr,
            min_conf=cfg.min_word_conf,
            native_binary=binary_native,
            native_scale=scale,
            ink=_page_ink(work),
        )
        all_lines = [ln for b in layout.blocks for ln in b.lines]
        ink = _layer_ink(ocr, work)
        body_words = samples_from_lines(all_lines, kinds=("body",), ink=ink)
        font_samples.body.extend(body_words)
        font_samples.titles.extend(samples_from_lines(all_lines, kinds=("title",), ink=ink))
        font_samples.texts.extend(ln.text for ln in all_lines)
        font_samples.per_page.append((body_words, work.sy))
        header_text = ""
        header_words: list[tuple[str, float]] = []
        for b in layout.blocks:
            for ln in b.lines:
                if ln.kind in ("header", "page_number"):
                    header_text = ln.text
                    header_words = [(w.text, w.conf) for w in ln.words]
                    break
            if header_text:
                break
        body_lines = [ln for b in layout.blocks for ln in b.lines if ln.kind in ("body", "title")]
        box = None
        if body_lines and layout.img_w > 0 and layout.img_h > 0:
            box = (
                min(ln.bbox[0] for ln in body_lines) / layout.img_w,
                min(ln.bbox[1] for ln in body_lines) / layout.img_h,
                max(ln.bbox[2] for ln in body_lines) / layout.img_w,
                max(ln.bbox[3] for ln in body_lines) / layout.img_h,
            )
        samples.append(
            {
                "index": i,
                "header_text": header_text,
                "header_words": header_words,
                "body_font_px": layout.body_font_px,
                "box": box,
            }
        )
    header = build_header_model([(s["index"], s["header_words"]) for s in samples if s["header_words"]])
    if len(samples) < MIN_SAMPLES:
        return None, font_samples, header
    model = build_document_model(samples)
    return model, font_samples, model.header


def _page_ink(work: PageImage) -> np.ndarray:
    """Máscara de tinta real (Otsu) de la página en la escala del OCR, sin las
    guías de índice; la usan las medidas de estilo (cursiva)."""
    gray = cv2.cvtColor(work.color(), cv2.COLOR_BGR2GRAY)
    erase_leaders(gray, work.leaders)
    return ink_mask(gray)


def _merge_page_contents(out, results) -> None:
    """Une los flujos de contenido de cada página construida en uno solo.

    Cada ``insert_text`` (una palabra, un punto de guía) añade un flujo nuevo a la
    página: ~300 por página y 2.400 objetos en un extracto de 8 páginas, con su
    sobrecarga (909 KB frente a 438 KB tras unirlos, medido). ``clean_contents``
    los fusiona sin cambiar el dibujo (render idéntico píxel a píxel, texto
    extraído idéntico). Solo en páginas que construye el programa: las copiadas
    del original (texto digital, fuera de rango) no se reescriben."""
    for r in results:
        if r.action in ("copied_text", "copied_range"):
            continue
        try:
            out[r.index].clean_contents()
        except Exception:
            continue


def _layer_note(ocr: OcrPage, work: PageImage, action: str) -> str:
    """Nota sobre la capa OCR invisible de la página de entrada, coherente con lo
    que se hizo de verdad (antes decía 'reconstruida como texto vectorial' en una
    portada conservada como imagen)."""
    if action != "rebuilt":
        return "tenía capa OCR invisible (p. ej. ocrmypdf); la página se conserva como imagen (la capa no se usa)"
    if ocr.engine == "pdf-layer":
        return "capa OCR existente reutilizada (pdf-layer): reconstruida como texto vectorial sin re-OCR"
    why = (
        "página de índice: la capa trae las guías de puntos como letras"
        if work.leaders
        else "capa insuficiente o de baja calidad"
    )
    return (
        f"tenía capa OCR invisible (p. ej. ocrmypdf) pero se re-OCRó la imagen ({why}): "
        "reconstruida como texto vectorial"
    )


def _layer_ink(ocr: OcrPage, work: PageImage):
    """Máscara de tinta para re-medir las palabras de una capa OCR reutilizada
    (sus cajas no son de tinta); None con OCR propio (sus cajas ya lo son)."""
    if ocr.engine != "pdf-layer":
        return None
    return ink_mask(cv2.cvtColor(work.color(), cv2.COLOR_BGR2GRAY))


def _document_body_size_pt(selector: FontSelector, font_samples: FontSamples) -> float | None:
    """Tamaño de cuerpo del documento (pt) con la fuente elegida: mediana de las
    estimaciones por página de la muestra."""
    metrics = ink_metrics_for(selector.current)
    sizes = []
    for words, sy in font_samples.per_page:
        px = estimate_size_px(metrics, words)
        if px:
            sizes.append(px * sy)
    return float(np.median(sizes)) if sizes else None


_PAGE_SIZE_TOLERANCE = 0.03
# R10a: una página no puede medir fuera de esta banda respecto al cuerpo del
# documento (el índice del Klein a 86 dpi medía 2.07x: entradas espaciadas
# engañaban al medidor de tamaño y la página salía al doble).
_PAGE_SIZE_CLAMP_LO = 0.6
_PAGE_SIZE_CLAMP_HI = 1.6


def _page_body_size_pt(metrics, words: list[WordSample], sy: float, doc_size_pt: float | None) -> float | None:
    """Tamaño de cuerpo de UNA página: si su propia medida está a ±3 % del tamaño
    del documento se usa el del documento (un único tamaño en todo el libro, sin
    ruido de página a página); si difiere más, la página es distinta (otra
    escala de escaneo, preliminares) y se usa su medida; sin palabras medibles,
    el del documento (o None: se queda el heurístico).

    R10a: una página NO puede medir más de 1,6× ni menos de 0,6× el cuerpo del
    documento. Medido en el índice del Klein (86 dpi): las entradas, muy
    espaciadas, engañan al medidor (22,7 pt frente a ~11 reales) y la página
    sale al doble de tamaño, amontonada y chocando con la guía de puntos. Ante
    una desviación absurda, hereda el cuerpo del documento.
    """
    px = estimate_size_px(metrics, words)
    if px is None:
        return doc_size_pt
    page_pt = px * sy
    if doc_size_pt and abs(page_pt / doc_size_pt - 1.0) <= _PAGE_SIZE_TOLERANCE:
        return doc_size_pt
    if doc_size_pt and not _PAGE_SIZE_CLAMP_LO <= page_pt / doc_size_pt <= _PAGE_SIZE_CLAMP_HI:
        return doc_size_pt
    return page_pt


def _refine_footnote_region(engine, gray, layout: PageLayout, language: str, min_conf: float):
    """Paso 5 (D5/D7): re-OCR de la REGIÓN de nota al pie completa (recorte
    reescalado 3x, psm 6) y sustitución de sus líneas, ordenadas por y dentro de
    la región. Devuelve el bbox de la región para conservarla como imagen si la
    nota falla (confianza baja antes y después); None si queda bien."""
    fn_lines = [ln for b in layout.blocks for ln in b.lines if ln.kind == "footnote"]
    if not fn_lines:
        return None
    bbox = (
        min(ln.bbox[0] for ln in fn_lines),
        min(ln.bbox[1] for ln in fn_lines),
        max(ln.bbox[2] for ln in fn_lines),
        max(ln.bbox[3] for ln in fn_lines),
    )
    old_words = [w for ln in fn_lines for w in ln.words]
    old_mean = _mean_conf(old_words)
    new_words = _refine_region(engine, gray, bbox, language, scale=3, psm=6, min_conf=min_conf)
    if new_words:
        new_mean = _mean_conf(new_words)
        if new_mean > old_mean or len(new_words) > len(old_words):
            new_lines = group_lines(new_words)
            for ln in new_lines:
                ln.kind = "footnote"
                ln.needs_refine = False
            new_lines.sort(key=lambda ln: ln.bbox[1])
            target = next((b for b in layout.blocks if any(ln.kind == "footnote" for ln in b.lines)), None)
            if target is None:
                target = Block(lines=[], bbox=bbox)
                layout.blocks.append(target)
            target.lines = new_lines
            target.bbox = (
                min(ln.bbox[0] for ln in new_lines),
                min(ln.bbox[1] for ln in new_lines),
                max(ln.bbox[2] for ln in new_lines),
                max(ln.bbox[3] for ln in new_lines),
            )
            return bbox if new_mean < min_conf else None
    return bbox if old_mean < min_conf else None


def _dirty_leader_numbers(layout: PageLayout) -> list:
    """(línea, caja) de las entradas de índice cuyo número (lo que queda a la
    derecha de la guía) no es fiable: no es un número de página limpio ('26:',
    '35)') o su nº de dígitos no cuadra con su anchura frente al resto de números
    de la página ('5717' leído en la caja de '577')."""
    entries = []
    for b in layout.blocks:
        for ln in b.lines:
            if ln.leader is None:
                continue
            mid = (ln.leader.x0 + ln.leader.x1) / 2
            post = [w for w in ln.words if w.cx >= mid]
            if post:
                entries.append((ln, post, "".join(w.text for w in post).strip()))
    clean = [(max(1, p[-1].x1 - p[0].x0)) / len(t) for _, p, t in entries if _PAGE_NUMBER_RE.match(t) and len(t) >= 2]
    digit_w = float(np.median(clean)) if len(clean) >= 3 else 0.0
    out = []
    for ln, post, text in entries:
        bad = not _PAGE_NUMBER_RE.match(text)
        if not bad and digit_w > 0:
            per = (post[-1].x1 - post[0].x0) / len(text)
            bad = abs(per / digit_w - 1.0) > _DIGIT_WIDTH_TOL
        if bad:
            out.append((ln, _bbox_of(post)))
    return out


_DIGIT_WIDTH_TOL = 0.20  # cifras de imprenta: ancho tabular


_ENTRY_NUMBER_RE = re.compile(r"^\d{1,3}\.?$")


def _refine_leader_entries(engine, gray, layout: PageLayout, cfg: JobConfig) -> int:
    """R10d: re-OCR de entradas de índice completas antes de recortes de imagen.

    Medido en el Klein a 86 dpi con tesseract: las entradas con palabras de baja
    confianza acababan como 8-7-4 recortes borrosos por página (el "desastre" del
    índice: parcheo de 86 dpi contra texto vectorial). El recorte de la ENTRADA
    completa reescalado 3x — el mismo patrón que las notas al pie
    (``_refine_footnote_region``) — recupera el texto antes de recurrir al
    parcheo. Si el re-OCR también falla, la palabra cae al recorte como antes.

    Solo aplica a motores con cajas por palabra (>= 2 reconocimientos en la
    entrada): los motores de caja por línea no lo necesitan (paddle leyó ese
    mismo índice sin un solo recorte)."""
    fixed = 0
    for block in layout.blocks:
        for ln in block.lines:
            if ln.leader is None or not ln.words or not any(w.low_conf for w in ln.words):
                continue
            h, w = gray.shape[:2]
            x0, y0, x1, y1 = ln.bbox
            pad = max(2, int((y1 - y0) * 0.3))
            px0, py0 = max(0, int(x0) - pad), max(0, int(y0) - pad)
            px1, py1 = min(w, int(x1) + pad), min(h, int(y1) + pad)
            if px1 - px0 < 4 or py1 - py0 < 4:
                continue
            crop = gray[py0:py1, px0:px1]
            crop = cv2.resize(crop, None, fx=3.0, fy=3.0, interpolation=cv2.INTER_CUBIC)
            try:
                ocr2 = engine.run(crop, cfg.language, psm=7)
            except TypeError:  # motores sin psm
                ocr2 = engine.run(crop, cfg.language)
            new = [w for w in ocr2.words if w.text.strip()]
            if len(new) < 2 or ocr2.mean_conf < max(cfg.min_word_conf or 0.0, 70.0):
                continue  # caja por línea o sigue dudoso: al recorte, como antes
            mapped = []
            for nw in new:
                w2 = RawWord(
                    text=nw.text,
                    x0=int(px0 + nw.x0 / 3.0),
                    y0=int(py0 + nw.y0 / 3.0),
                    x1=int(px0 + nw.x1 / 3.0),
                    y1=int(py0 + nw.y1 / 3.0),
                    conf=nw.conf,
                )
                mid2 = (w2.x0 + w2.x1) / 2
                orig = min(ln.words, key=lambda ow: abs(ow.cx - mid2))
                if abs(orig.cx - mid2) < max(8.0, float(orig.x1 - orig.x0)):
                    w2.bold, w2.italic = orig.bold, orig.italic
                mapped.append(w2)
            ln.words = mapped
            fixed += 1
    return fixed


def _lexical_recover(layout: PageLayout, language: str) -> tuple[int, int]:
    """R11: el diccionario arbitra las palabras de baja confianza.

    Palabra que EXISTE (diccionario español, o dígito, o sigla con puntos) con
    confianza >= 45 -> se acepta como texto (medido en el Klein: "humana",
    "Estados", los numerales 1-5 y números de página caían al recorte siendo
    palabras perfectamente legibles). Palabra que no existe -> NO se toca: el
    camino conservador de siempre (nunca se inventa un candidato: los nombres
    propios están fuera del diccionario y son válidos)."""
    if not lexicon.available():
        return 0, 0
    accepted = 0
    for block in layout.blocks:
        for ln in block.lines:
            for w in ln.words:
                if w.low_conf and lexicon.recover_word(w.text, w.conf, language):
                    w.low_conf = False
                    accepted += 1
    return accepted


def _rescue_lost_regions(engine, gray, layout: PageLayout, boxes, cfg: JobConfig):
    """R11c: rescate de tinta no reclamada por el OCR (las "palabra(s) que el
    OCR no pudo leer") con re-OCR del hueco a 4x + árbitro léxico.

    Medido en el Klein 86 dpi: "humana", los numerales "1."-"5." de las
    entradas y números de página del índice eran TINTA SIN PALABRA (Tesseract
    ni siquiera las devolvía: el árbitro de palabras no podía salvarlas) y
    caían a recorte de imagen. Ahora cada hueco se re-OCRa; si TODAS las
    palabras resultantes existen en el diccionario (o son dígitos, conf >= 45)
    se añaden a su línea como texto; si no, el hueco conserva el recorte de
    siempre (criterio conservador: no se inventa)."""
    if not lexicon.available() or not boxes:
        return boxes, 0
    rescued = 0
    remaining = []
    lines = [ln for b in layout.blocks for ln in b.lines if ln.words]
    for box in boxes:
        line = _nearest_line_for_box(lines, box)
        if line is None:
            remaining.append(box)
            continue
        words = _refine_region(engine, gray, box, cfg.language, scale=4, psm=7, min_conf=45)
        if not words or not all(lexicon.recover_word(w.text, w.conf, cfg.language) or w.conf >= 85 for w in words):
            remaining.append(box)
            continue
        for w in words:
            w.low_conf = False
        line.words = sorted([*line.words, *words], key=lambda w: w.x0)
        line.bbox = (
            min(line.bbox[0], min(w.x0 for w in words)),
            min(line.bbox[1], min(w.y0 for w in words)),
            max(line.bbox[2], max(w.x1 for w in words)),
            max(line.bbox[3], max(w.y1 for w in words)),
        )
        rescued += len(words)
    return remaining, rescued


def _nearest_line_for_box(lines, box):
    """Línea de la misma FILA que una caja de tinta no reclamada (R11c).

    Emparejamiento por fila con holgura vertical (±0,75 alturas de línea, no
    ±4 px: los huecos miden como una palabra GRANDE y su centro no cae dentro
    de la caja de la línea) y SIN restricción horizontal dura: los numerales
    "1."-"5." de las entradas están a la izquierda de donde empieza la caja
    de su línea (por eso el OCR no los leyó); la distancia horizontal solo
    desempata entre líneas de la misma fila."""
    cy = (box[1] + box[3]) / 2.0
    cx = (box[0] + box[2]) / 2.0
    best = None
    best_key = None
    for ln in lines:
        h = max(8.0, ln.bbox[3] - ln.bbox[1])
        vy = max(ln.bbox[1] - cy, cy - ln.bbox[3], 0.0)
        if vy > 0.75 * h:
            continue
        hx = max(ln.bbox[0] - cx, cx - ln.bbox[2], 0.0)
        key = (vy, hx)
        if best_key is None or key < best_key:
            best, best_key = ln, key
    return best


def _toc_dubious_words(layout: PageLayout, leaders) -> list:
    """Página de índice (>= 2 guías asociadas): las palabras de confianza baja de
    las entradas ('15100231' conf. 12 por la cursiva 'tsunami»') se conservan como
    imagen en su sitio, no como texto dudoso. Cabeceras y folios no: se reparan
    con su plantilla."""
    if sum(1 for r in leaders if r.attached) < 2:
        return []
    out = []
    for b in layout.blocks:
        for ln in b.lines:
            if ln.kind in ("header", "footer", "page_number", "rule"):
                continue
            keep = []
            for w in ln.words:
                if w.low_conf:
                    out.append((float(w.x0), float(w.y0), float(w.x1), float(w.y1)))
                else:
                    keep.append(w)
            ln.words = keep
    return out


def _dirty_entry_number_slots(layout: PageLayout, leaders) -> list:
    """Página de índice: (línea, palabras) del hueco del número de entrada (el
    margen izquierdo, antes de la columna del título) cuando no es un número
    limpio ('.', '-', '1NA .', 'No)'). La columna sale de las entradas que sí se
    leyeron bien ('10.', '11.'); sin al menos 2, no se toca nada."""
    if sum(1 for r in leaders if r.attached) < 2:
        return []
    lines = [ln for b in layout.blocks for ln in b.lines if len(ln.words) >= 3 and ln.kind == "body"]
    clean = [ln for ln in lines if _ENTRY_NUMBER_RE.match(ln.words[0].text)]
    if len(clean) < 2:
        return []
    col = float(np.median([ln.words[1].x0 for ln in clean]))
    num_x0 = float(np.median([ln.words[0].x0 for ln in clean]))
    gap = float(np.median([ln.words[1].x0 - ln.words[0].x1 for ln in clean]))
    out = []
    for ln in lines:
        slot = [w for w in ln.words if w.x1 <= col - 0.5 * gap]
        if not slot or slot[0].x0 > col:
            continue
        if slot[0].x0 < num_x0 - 3 * gap:  # no es la columna de números de entrada
            continue
        text = "".join(w.text for w in slot)
        if not _ENTRY_NUMBER_RE.match(text):
            # la caja OCR de '.' o '-' cubre solo ese signo, no el dígito que lo
            # precede: el hueco es toda la columna de números de la línea
            box = (
                min(min(w.x0 for w in slot), num_x0 - 0.5 * gap),
                min(ln.bbox[1], min(w.y0 for w in slot)),
                max(w.x1 for w in slot),
                max(ln.bbox[3], max(w.y1 for w in slot)),
            )
            out.append((ln, slot, box))
    return out


def _recover_entry_number(engine, gray: np.ndarray, line: Line, words: list, box, cfg: JobConfig) -> bool:
    """Re-OCR (psm 7, 4x) del hueco del número de entrada; si sale un número de
    entrada limpio, sustituye a la basura."""
    new = _refine_region(engine, gray, box, cfg.language, scale=4, psm=7, min_conf=cfg.min_word_conf)
    if not new:
        return False
    text = "".join(w.text for w in new).strip()
    if not _ENTRY_NUMBER_RE.match(text):
        return False
    # R11: un número recuperado existe aunque el OCR dude un poco (>= 45):
    # medido en el Klein, números de página del índice caían al recorte
    if any(w.low_conf and w.conf < 45.0 for w in new):
        return False
    merged = RawWord(
        text=text,
        x0=min(w.x0 for w in new),
        y0=min(w.y0 for w in new),
        x1=max(w.x1 for w in new),
        y1=max(w.y1 for w in new),
        conf=min(w.conf for w in new),
    )
    rest = [w for w in line.words if all(w is not x for x in words)]
    line.words = [merged, *rest]
    return True


def _recover_leader_number(
    engine, gray: np.ndarray, layout: PageLayout, box, cfg: JobConfig, line: Line | None = None
) -> bool:
    """Re-OCR (psm 7, 4x) del número de una entrada de índice que falta o salió
    sucio; si sale un número limpio se coloca en la línea de su guía
    (sustituyendo lo que hubiera a la derecha de la guía)."""
    words = _refine_region(engine, gray, box, cfg.language, scale=4, psm=7, min_conf=cfg.min_word_conf)
    if not words:
        return False
    text = "".join(w.text for w in words).strip()
    if not _PAGE_NUMBER_RE.match(text) or any(w.low_conf for w in words):
        return False
    target = line
    if target is None:
        cy = (box[1] + box[3]) / 2
        for b in layout.blocks:
            for ln in b.lines:
                if ln.leader is not None and abs(ln.leader.cy - cy) <= (box[3] - box[1]):
                    target = ln
    if target is None:
        return False
    mid = (target.leader.x0 + target.leader.x1) / 2
    target.words = [w for w in target.words if w.cx < mid]
    merged = RawWord(
        text=text,
        x0=min(w.x0 for w in words),
        y0=min(w.y0 for w in words),
        x1=max(w.x1 for w in words),
        y1=max(w.y1 for w in words),
        conf=min(w.conf for w in words),
    )
    target.words = sorted([*target.words, merged], key=lambda w: w.x0)
    return True


def _fallback_covers_page(layout: PageLayout, fallback_regions: list) -> bool:
    """True si las regiones fallback cubren > 90 % de las líneas de texto: la
    página quedaría casi vacía de texto vectorial, así que es mejor conservarla
    como imagen completa."""
    total = sum(len(b.lines) for b in layout.blocks)
    if total == 0:
        return False
    n_fb = sum(1 for b in layout.blocks for ln in b.lines if _in_fallback(ln, fallback_regions))
    return n_fb / total > 0.9


MAX_PATCH_REGIONS = 10
MAX_PATCH_AREA = 0.25
MIN_PATCH_AREA_FOR_COUNT = 0.15  # un recorte de línea pesa 3-5 % del texto; uno de palabra 1-2 %


def _too_patched(layout: PageLayout, fallback_regions: list) -> str | None:
    """Anti-parcheo: una página que necesita muchas regiones de fallback no es
    reconstruible línea a línea y saldría como mosaico de texto y recortes (p3
    de la prueba 14: 10 recortes). Devuelve el motivo si hay >= MAX_PATCH_REGIONS
    regiones o cubren >= MAX_PATCH_AREA del área de texto; None si no."""
    if not fallback_regions:
        return None
    text_area = sum(
        (ln.bbox[2] - ln.bbox[0]) * (ln.bbox[3] - ln.bbox[1]) for b in layout.blocks for ln in b.lines if ln.words
    )
    if text_area <= 0:
        return f"{len(fallback_regions)} regiones de fallback" if len(fallback_regions) >= MAX_PATCH_REGIONS else None
    frac = sum(max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1]) for r in fallback_regions) / text_area
    if frac >= MAX_PATCH_AREA:
        return f"regiones de fallback sobre el {100 * frac:.0f} % del texto"
    # muchas regiones solo es mosaico si además pesan: una docena de recortes de
    # palabra (números de entrada ilegibles de un índice) no lo es; diez líneas sí
    if len(fallback_regions) >= MAX_PATCH_REGIONS and frac >= MIN_PATCH_AREA_FOR_COUNT:
        return f"{len(fallback_regions)} regiones de fallback ({100 * frac:.0f} % del texto)"
    return None


class JobCancelled(Exception):
    """El trabajo se canceló a petición del usuario (GUI); no se escribe salida."""


def _check_cancel(cancel_event, pool: ThreadPoolExecutor | None = None) -> None:
    """Lanza JobCancelled si se pidió cancelar; descarta antes los OCR en cola."""
    if cancel_event is not None and cancel_event.is_set():
        if pool is not None:
            pool.shutdown(wait=False, cancel_futures=True)
        raise JobCancelled("trabajo cancelado por el usuario")


def run_job(cfg: JobConfig, progress_cb=None, cancel_event=None) -> Report:
    """Ejecuta un trabajo de reconstrucción completo y devuelve el informe.

    ``progress_cb(fase, actual, total, mensaje)`` informa del avance;
    ``cancel_event`` (``threading.Event``) permite cancelar entre páginas: se
    lanza ``JobCancelled`` y el destino no se toca (la salida solo se escribe al
    final, en un temporal que se mueve atómicamente)."""
    t0 = time.monotonic()
    cfg = cfg.resolved()
    src_path = Path(cfg.input_path).resolve()
    dst_path = Path(cfg.output_path).resolve()
    if not src_path.is_file():
        raise FileNotFoundError(f"No existe el archivo de entrada: {src_path}")
    if src_path == dst_path:
        raise ValueError("La salida debe ser distinta de la entrada (el original nunca se modifica)")
    if dst_path.exists() and not cfg.overwrite:
        raise FileExistsError(f"Ya existe {dst_path} (usa --overwrite para reemplazarla)")
    dst_path.parent.mkdir(parents=True, exist_ok=True)

    src = pymupdf.open(src_path)
    out = pymupdf.open()
    prev_mupdf_errors = pymupdf.TOOLS.mupdf_display_errors()
    pymupdf.TOOLS.mupdf_display_errors(False)
    try:
        # Metadatos del ejemplar (R-META): lo aportado por el usuario manda;
        # el resto se hereda del original; nunca se inventa nada.
        meta = {k: v for k, v in (src.metadata or {}).items() if v}
        for key, value in (
            ("title", cfg.meta_title),
            ("author", cfg.meta_author),
            ("subject", cfg.meta_subject),
            ("keywords", cfg.meta_keywords),
        ):
            if value:
                meta[key] = value
        out.set_metadata(meta)
        meta_applied = [
            k
            for k, v in (
                ("título", cfg.meta_title),
                ("autor", cfg.meta_author),
                ("tema", cfg.meta_subject),
                ("palabras clave", cfg.meta_keywords),
            )
            if v
        ]
        infos = analyze_document(src)
        total = src.page_count
        selected = cfg.pages if cfg.pages is not None else set(range(1, total + 1))
        selected = {p for p in selected if 1 <= p <= total}

        engine = get_engine(cfg.engine)
        selector = FontSelector(
            fixed_family=cfg.font,
            fixed_headings=cfg.font_headings,
            mode=cfg.font_auto,
            extra_candidates=tuple(cfg.font_candidates),
            extra_dirs=tuple(cfg.extra_font_dirs),
        )

        results: list[PageResult] = []
        workers = max(1, cfg.workers)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending: dict[int, tuple] = {}
            _check_cancel(cancel_event)
            _progress(progress_cb, "muestreo", 0, total, "Modelo del documento y elección de fuente")
            doc_model, font_samples, header_model = _sample_document_model(
                pool, src, infos, selected, cfg, engine, pending
            )
            _check_cancel(cancel_event, pool)
            selector.choose_document(font_samples.body, font_samples.titles, font_samples.texts)
            doc_size_pt = _document_body_size_pt(selector, font_samples)
            if doc_size_pt:
                selector.notes.append(f"tamaño de cuerpo medido por métrica: {doc_size_pt:.2f} pt")
            cache = FontCache(selector.current, selector.headings)

            def submit(index: int) -> None:
                """Renderiza y limpia a resolución nativa (barato) y lanza el OCR
                en paralelo sobre la imagen reescalada a ``cfg.ocr_dpi``. Si la
                página ya tiene capa OCR invisible reutilizable, no se lanza OCR."""
                work, binary_native, scale, gray_ocr = _prepare_page(src, index, cfg)
                layer = _layer_ocr_for(src, index, infos[index], work, cfg)
                source = layer if layer is not None else pool.submit(engine.run, gray_ocr, cfg.language)
                pending[index] = (infos[index], work, binary_native, scale, source)

            for index in range(total):
                _check_cancel(cancel_event, pool)
                page_no = index + 1
                info = infos[index]
                _progress(progress_cb, "análisis", index, total, f"Página {page_no}/{total}")
                if page_no not in selected:
                    out.insert_pdf(src, from_page=index, to_page=index)
                    results.append(PageResult(index=index, action="copied_range", notes=["fuera del rango --pages"]))
                    continue
                if info.has_digital_text:
                    out.insert_pdf(src, from_page=index, to_page=index)
                    results.append(PageResult(index=index, action="copied_text", notes=["ya tenía texto digital"]))
                    continue
                if info.is_blank:
                    new_output_page(out, src[index])
                    results.append(PageResult(index=index, action="blank"))
                    continue

                if index not in pending:
                    submit(index)
                for ahead in range(1, workers + 1):
                    j = index + ahead
                    if (
                        j < total
                        and j not in pending
                        and (j + 1) in selected
                        and not infos[j].has_digital_text
                        and not infos[j].is_blank
                    ):
                        submit(j)

                _progress(progress_cb, "ocr", page_no, total, f"OCR página {page_no}/{total}")
                w_info, img, binary_native, scale, source = pending.pop(index)
                try:
                    ocr = _resolve_ocr(source, src, index, w_info, img, cfg)
                except Exception as exc:
                    new_output_page(out, src[index])
                    insert_fallback_image(out[-1], img, cfg.image_quality)
                    results.append(
                        PageResult(index=index, action="image_fallback", notes=[f"REVISAR: error de OCR: {exc}"])
                    )
                    continue

                if scale > 1.0:
                    binary_ocr = cv2.resize(binary_native, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
                else:
                    binary_ocr = binary_native
                layout = build_layout(
                    ocr,
                    binary_ocr,
                    min_conf=cfg.min_word_conf,
                    native_binary=binary_native,
                    native_scale=scale,
                    model=doc_model,
                    ink=_page_ink(img),
                )
                fallback_regions: list = []
                extra_notes: list[str] = []
                lex_accepted = _lexical_recover(layout, cfg.language)
                if lex_accepted:
                    extra_notes.append(
                        f"árb. léxico: {lex_accepted} palabra(s) de baja confianza aceptada(s) por existir en el diccionario"
                    )
                if img.leaders:
                    removed, missing = attach_leaders(layout, img.leaders)
                    gray_entries = cv2.cvtColor(img.color(), cv2.COLOR_BGR2GRAY)
                    erase_leaders(gray_entries, img.leaders)
                    refined_entries = _refine_leader_entries(engine, gray_entries, layout, cfg)
                    if refined_entries:
                        extra_notes.append(
                            f"índice: {refined_entries} entrada(s) re-OCRada(s) a 3x para recuperar texto de baja confianza (antes: recorte de imagen)"
                        )
                    dubious = _toc_dubious_words(layout, img.leaders)
                    if dubious:
                        fallback_regions.extend(dubious)
                        extra_notes.append(
                            f"índice: {len(dubious)} palabra(s) de confianza baja conservada(s) como imagen "
                            "(texto dudoso en una entrada)"
                        )
                    dirty = _dirty_leader_numbers(layout)
                    slots = _dirty_entry_number_slots(layout, img.leaders)
                    if slots:
                        gray_fix = cv2.cvtColor(img.color(), cv2.COLOR_BGR2GRAY)
                        erase_leaders(gray_fix, img.leaders)
                        for line, words, box in slots:
                            if not _recover_entry_number(engine, gray_fix, line, words, box, cfg):
                                fallback_regions.append(box)
                                line.words = [w for w in line.words if all(w is not x for x in words)]
                                extra_notes.append(
                                    "número de entrada de índice ilegible conservado como imagen en su sitio"
                                )
                    if missing or dirty:
                        gray_fix = cv2.cvtColor(img.color(), cv2.COLOR_BGR2GRAY)
                        erase_leaders(gray_fix, img.leaders)
                        for line, box in [*((None, b) for b in missing), *dirty]:
                            if not _recover_leader_number(engine, gray_fix, layout, box, cfg, line=line):
                                fallback_regions.append(box)
                                if line is not None:
                                    mid = (line.leader.x0 + line.leader.x1) / 2
                                    line.words = [w for w in line.words if w.cx < mid]
                                    if line.words:
                                        line.bbox = _bbox_of(line.words)
                                extra_notes.append(
                                    "REVISAR: número de una entrada de índice ilegible; zona conservada como imagen"
                                )
                    extra_notes.append(
                        f"índice: {len(img.leaders)} guía(s) de puntos detectadas en la imagen, borradas antes del OCR "
                        f"y dibujadas como puntos reales"
                        + (f" ({removed} token(s) residual(es) descartados)" if removed else "")
                    )
                footnote_dubious = any(
                    ln.kind == "footnote" and (ln.needs_refine or any(w.low_conf for w in ln.words))
                    for b in layout.blocks
                    for ln in b.lines
                )
                if any(ln.needs_refine for b in layout.blocks for ln in b.lines) or footnote_dubious:
                    gray_ocr = cv2.cvtColor(img.color(), cv2.COLOR_BGR2GRAY)
                    erase_leaders(gray_ocr, img.leaders)
                    for block in layout.blocks:
                        for line in block.lines:
                            if line.kind in ("rule", "footnote") or not line.needs_refine:
                                continue
                            ok, fb = _refine_line(engine, gray_ocr, line, cfg.language, cfg.min_word_conf)
                            if fb or (
                                not ok and _mean_conf([w for w in line.words if not w.low_conf]) < cfg.min_word_conf
                            ):
                                fallback_regions.append(line.bbox)
                    if footnote_dubious:
                        fb_region = _refine_footnote_region(engine, gray_ocr, layout, cfg.language, cfg.min_word_conf)
                        if fb_region is not None and fb_region not in fallback_regions:
                            fallback_regions.append(fb_region)
                # siempre se ejecuta: con modelo valida/corrige por plantilla;
                # sin modelo (pocas páginas) al menos limpia la basura del OCR
                header_notes: list[str] = apply_header_model(layout, index, header_model, fallback_regions)
                if cfg.keep_figures:
                    if scale > 1.0:
                        ocr_native = OcrPage(
                            words=[
                                RawWord(
                                    text=w.text,
                                    x0=int(w.x0 / scale),
                                    y0=int(w.y0 / scale),
                                    x1=int(w.x1 / scale),
                                    y1=int(w.y1 / scale),
                                    conf=w.conf,
                                    block_hint=w.block_hint,
                                    line_hint=w.line_hint,
                                )
                                for w in ocr.words
                            ],
                            img_w=binary_native.shape[1],
                            img_h=binary_native.shape[0],
                            engine=ocr.engine,
                        )
                    else:
                        ocr_native = ocr
                    figs_native = detect_figures(
                        binary_native,
                        ocr_native,
                        min_area_frac=cfg.figure_min_area_frac,
                        keep_dubious=cfg.keep_dubious_figures,
                    )
                    figures = [
                        FigureRegion(
                            bbox=(f.bbox[0] * scale, f.bbox[1] * scale, f.bbox[2] * scale, f.bbox[3] * scale),
                            kind=f.kind,
                            dubious=f.dubious,
                        )
                        for f in figs_native
                    ]
                else:
                    figures = []
                # palabras que se perderían en silencio (conf. ínfima o no vistas
                # por el OCR): se conservan como recorte de imagen en su sitio
                gray_uc = cv2.cvtColor(img.color(), cv2.COLOR_BGR2GRAY)
                erase_leaders(gray_uc, img.leaders)
                lost = unclaimed_text_regions(
                    gray_uc,
                    layout,
                    ocr.words,
                    LOW_CONF_FLOOR,
                    exclude_boxes=[f.bbox for f in figures] + [r.bbox for r in layout.rules] + fallback_regions,
                )
                lost = clip_to_leaders(lost, img.leaders)
                if lost:
                    lost, rescued = _rescue_lost_regions(engine, gray_uc, layout, lost, cfg)
                    if rescued:
                        extra_notes.append(
                            f"árb. léxico: {rescued} palabra(s) no reclamada(s) recuperada(s) con re-OCR a 4x + diccionario (antes: recorte de imagen)"
                        )
                if lost:
                    fallback_regions.extend(lost)
                    extra_notes.append(
                        f"{len(lost)} palabra(s) que el OCR no pudo leer conservada(s) como imagen en su sitio"
                    )
                action, notes = evaluate_page(ocr, w_info, cfg, layout)
                if action == "text" and fallback_regions and _fallback_covers_page(layout, fallback_regions):
                    action = "image_fallback"
                    notes = notes + [
                        "REVISAR: >90 % de las líneas cayó en fallback de región; página conservada como imagen completa"
                    ]
                elif action == "text" and (why := _too_patched(layout, fallback_regions)):
                    action = "image_fallback"
                    notes = notes + [
                        f"REVISAR: {why}: la página no es reconstruible línea a línea; "
                        "conservada como imagen completa en lugar de un mosaico"
                    ]

                _progress(progress_cb, "reconstrucción", page_no, total, f"Reconstruyendo página {page_no}/{total}")
                if action == "text":
                    body_size_pt = None
                    font_note = None
                    doc_fontset = cache.fontset
                    page_lines = [ln for b in layout.blocks for ln in b.lines]
                    page_words = samples_from_lines(page_lines, kinds=("body",), ink=_layer_ink(ocr, img))
                    page_fontset, font_note = selector.page_fontset(page_words, [ln.text for ln in page_lines])
                    cache.fontset = page_fontset
                    page_doc_size = doc_size_pt if page_fontset is doc_fontset else None
                    body_size_pt = _page_body_size_pt(ink_metrics_for(page_fontset), page_words, img.sy, page_doc_size)
                    try:
                        res = rebuild_page(
                            out,
                            src[index],
                            img,
                            layout,
                            figures,
                            cache,
                            cfg,
                            ocr,
                            fallback_regions=fallback_regions,
                            body_size_pt=body_size_pt,
                        )
                    finally:
                        cache.fontset = doc_fontset
                    if font_note:
                        res.notes.append(font_note)
                    res.notes.extend(notes)
                    res.notes.extend(header_notes)
                    res.notes.extend(extra_notes)
                    if fallback_regions:
                        res.notes.append(
                            f"{len(fallback_regions)} región(es) conservada(s) como imagen por baja confianza o cabecera dudosa"
                        )
                else:
                    page = new_output_page(out, src[index])
                    if is_full_art_page(w_info, ocr):
                        insert_art_image(page, img, cfg.image_quality)
                    else:
                        insert_fallback_image(page, img, cfg.image_quality)
                    res = PageResult(
                        index=index,
                        action="image_fallback",
                        words=len(ocr.words),
                        mean_conf=ocr.mean_conf,
                        notes=notes + header_notes,
                    )
                if w_info.has_ocr_layer:
                    res.notes.append(_layer_note(ocr, img, res.action))
                results.append(res)

        _check_cancel(cancel_event)
        _progress(progress_cb, "guardado", total, total, "Guardando PDF de salida")
        _merge_page_contents(out, results)
        try:
            out.subset_fonts()
        except Exception as exc:
            selector.notes.append(f"no se pudo subsetear las fuentes ({type(exc).__name__}); embebidas completas")
        fd, tmp_name = tempfile.mkstemp(prefix="bookrebuilder_", suffix=".pdf", dir=str(dst_path.parent))
        os.close(fd)
        try:
            out.save(tmp_name, garbage=4, deflate=True, use_objstms=1)
            os.replace(tmp_name, dst_path)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise
    finally:
        pymupdf.TOOLS.mupdf_display_errors(prev_mupdf_errors)
        out.close()
        src.close()

    report = Report(src=src_path, dst=dst_path, pages_total=total)
    report.src_bytes = src_path.stat().st_size
    report.dst_bytes = dst_path.stat().st_size
    report.duration_s = time.monotonic() - t0
    report.page_results = results
    report.font_notes = list(selector.notes)
    if meta_applied:
        report.meta_notes = ["aplicados: " + ", ".join(meta_applied)]
    elif any(v for v in (cfg.meta_title, cfg.meta_author, cfg.meta_subject, cfg.meta_keywords) if v is not None):
        report.meta_notes = ["aviso: se solicitaron metadatos pero no llegó ninguno al informe; revisar JobConfig"]
    confs = [r.mean_conf for r in results if r.words > 0]
    for r in results:
        if r.action == "rebuilt":
            report.pages_rebuilt += 1
        elif r.action == "image_fallback":
            report.pages_image_fallback += 1
        elif r.action == "blank":
            report.pages_blank += 1
        else:
            report.pages_copied += 1
        report.words_total += r.words
        report.figures_kept += r.figures
        if r.needs_review:
            report.review_pages.append(r.index + 1)
    if confs:
        report.mean_conf = sum(confs) / len(confs)
    return report
