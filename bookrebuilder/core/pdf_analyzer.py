"""Módulo 1 — análisis del PDF de entrada.

Detecta número de páginas, dimensiones, orientación, resolución de las
imágenes embebidas, modo de color, páginas con texto digital ya presente y
páginas (casi) vacías.
"""

from __future__ import annotations

import re

import pymupdf

from .model import OcrPage, PageInfo, RawWord

_BLANK_INK_FRACTION = 0.0008
_COLOR_SATURATION_THRESHOLD = 8.0


def _classify_color(pix: pymupdf.Pixmap) -> str:
    """Clasifica una página renderizada a baja resolución como color/grises/bn."""
    import numpy as np

    arr = np.frombuffer(pix.samples, np.uint8)
    if pix.n >= 3:
        arr = arr.reshape(pix.height, pix.width, pix.n)[:, :, :3]
        sat = np.abs(arr[:, :, 0].astype(int) - arr[:, :, 2].astype(int)).mean()
        if sat > _COLOR_SATURATION_THRESHOLD:
            return "color"
        gray = arr.mean(axis=2)
    else:
        gray = arr.reshape(pix.height, pix.width)
    frac_extreme = float(((gray < 60) | (gray > 220)).mean())
    return "bn" if frac_extreme > 0.02 and float(gray.std()) > 40 else "grises"


def _has_visible_text(page: pymupdf.Page) -> bool:
    """Devuelve True si la página tiene texto visible (render mode != 3).

    Las capas OCR invisibles de otras herramientas (p. ej. ocrmypdf) usan el
    render mode 3: son texto para el extractor pero no son texto digital real;
    la página sigue siendo un escaneo y debe reconstruirse, no copiarse.
    """
    try:
        trace = page.get_texttrace()
    except Exception:
        return True
    return any(span["type"] != 3 and span["chars"] for span in trace)


def analyze_page(doc: pymupdf.Document, index: int) -> PageInfo:
    """Analiza la página ``index`` (0-based) del documento."""
    page = doc[index]
    rect = page.rect
    words = page.get_text("words")
    has_text = len(words) > 0
    has_visible = has_text and _has_visible_text(page)
    has_ocr_layer = has_text and not has_visible

    image_dpi = None
    best_area = 0.0
    for img in page.get_images(full=True):
        xref = img[0]
        try:
            rects = page.get_image_rects(xref)
        except Exception:
            continue
        for r in rects:
            area = r.width * r.height
            if area > best_area:
                best_area = area
                try:
                    info = doc.extract_image(xref)
                    iw = info["width"]
                    image_dpi = iw / (r.width / 72.0) if r.width > 0 else None
                except Exception:
                    image_dpi = None
    page_area = rect.width * rect.height
    image_covers = page_area > 0 and best_area >= 0.9 * page_area

    pix = page.get_pixmap(dpi=72, colorspace=pymupdf.csRGB, alpha=False)
    import numpy as np

    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
    gray = arr.mean(axis=2)
    ink_fraction = float((gray < 200).mean())
    dark_ink_fraction = float((gray < 80).mean())
    color_mode = _classify_color(pix)
    is_blank = ink_fraction < _BLANK_INK_FRACTION

    return PageInfo(
        index=index,
        width_pt=rect.width,
        height_pt=rect.height,
        rotation=page.rotation,
        has_digital_text=has_visible,
        has_ocr_layer=has_ocr_layer,
        is_blank=is_blank,
        color_mode=color_mode,
        image_dpi=image_dpi,
        image_covers_page=image_covers,
        ink_fraction=ink_fraction,
        dark_ink_fraction=dark_ink_fraction,
    )


def analyze_document(doc: pymupdf.Document) -> list[PageInfo]:
    """Analiza todas las páginas del documento."""
    return [analyze_page(doc, i) for i in range(doc.page_count)]


def ocr_from_pdf_layer(page: pymupdf.Page, work) -> OcrPage | None:
    """Extrae la capa de texto invisible existente (p. ej. ocrmypdf) como OcrPage.

    Las coordenadas (puntos del PDF) se trasladan a píxeles del espacio de
    ``work`` (la imagen de la página reescalada a ocr_dpi) con el mismo mapeo
    que usa PageImage: px = (pt - o) / s. Confianza 100 (la capa ya fue producida
    por otro motor con sus propios umbrales). Devuelve None si la página no tiene
    capa utilizable (rotación, pocas palabras, texto vacío)."""
    if page.rotation:
        return None
    words: list[RawWord] = []
    for w in page.get_text("words"):
        text = w[4]
        if not text.strip():
            continue
        words.append(
            RawWord(
                text=text,
                x0=round((w[0] - work.ox) / work.sx),
                y0=round((w[1] - work.oy) / work.sy),
                x1=round((w[2] - work.ox) / work.sx),
                y1=round((w[3] - work.oy) / work.sy),
                conf=100.0,
            )
        )
    if len(words) < 10:
        return None
    return OcrPage(words=words, img_w=work.w, img_h=work.h, engine="pdf-layer")


def layer_quality(words) -> float:
    """Calidad estimada de una capa OCR existente (0..1): fracción de tokens con
    al menos un carácter alfanumérico y longitud >= 2 (o dígitos). Una capa
    basura ('~ __ ::' ...) puntúa bajo y se descarta para re-OCRear la imagen."""
    toks = [w.text.strip() for w in words if w.text.strip()]
    if not toks:
        return 0.0
    good = sum(1 for t in toks if re.search(r"[^\W_]", t) and (len(t) >= 2 or t.isdigit() or t.isalpha()))
    return good / len(toks)
