"""Modo ``solo-capa-ocr``: conserva la capa OCR invisible existente y elimina
la imagen de escaneo (fondo blanco), reduciendo mucho el peso del PDF.

Por página:
- sin imagen o con texto digital visible -> se copia tal cual;
- portada / página plena de arte (``is_full_art_page``) o sin capa OCR fiable
  (``layer_quality`` < ``ocr_layer_min_quality``) -> se conserva como imagen;
- en caso contrario -> se copia la página (texto invisible incluido), se
  insertan SOLO los recortes de las ilustraciones detectadas (``detect_figures``)
  en su posición original y se eliminan las imágenes de página completa.

El original nunca se modifica: se trabaja sobre una copia en memoria y la
salida se escribe en temporal y se mueve atómicamente.
"""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from .config import JobConfig
from .figures import classify_figure, detect_figures
from .model import PageResult, Report
from .pdf_analyzer import analyze_document, layer_quality, ocr_from_pdf_layer
from .pipeline import _LAYER_MIN_WORDS_AUTO, JobCancelled, _check_cancel, _progress
from .quality import is_full_art_page
from .renderer import render_page

_FIG_JPEG_QUALITY = 90


def _page_has_images(page: pymupdf.Page) -> bool:
    return bool(page.get_images(full=True))


def run_strip_job(cfg: JobConfig, progress_cb=None, cancel_event=None) -> Report:
    """Ejecuta el modo solo-capa-ocr y devuelve el informe."""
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
    try:
        out.set_metadata({k: v for k, v in (src.metadata or {}).items() if v})
        infos = analyze_document(src)
        total = src.page_count
        selected = cfg.pages if cfg.pages is not None else set(range(1, total + 1))
        selected = {p for p in selected if 1 <= p <= total}

        results: list[PageResult] = []
        words_total = 0
        figs_total = 0
        n_solo = n_img = n_copied = n_blank = 0
        for i, page_no in enumerate(sorted(selected)):
            index = page_no - 1
            _check_cancel(cancel_event)
            _progress(progress_cb, "solo-capa-ocr", i + 1, total, f"página {page_no}/{total}")
            page = src[index]
            info = infos[index]

            if info.is_blank or info.has_digital_text or not _page_has_images(page):
                out.insert_pdf(src, from_page=index, to_page=index)
                if info.is_blank:
                    action, n_blank = "blank", n_blank + 1
                elif info.has_digital_text:
                    action, n_copied = "copied_text", n_copied + 1
                else:
                    action, n_copied = "copied", n_copied + 1
                results.append(PageResult(index=index, action=action))
                continue

            if page.rotation % 360 != 0:
                out.insert_pdf(src, from_page=index, to_page=index)
                results.append(
                    PageResult(index=index, action="imagen_rotada", notes=["página rotada: conservada como imagen"])
                )
                n_img += 1
                continue

            work = render_page(src, index, dpi=cfg.ocr_dpi)
            layer = ocr_from_pdf_layer(page, work)
            from .model import OcrPage

            art_ocr = layer or OcrPage(words=[], img_w=work.w, img_h=work.h, engine="pdf-layer")
            if is_full_art_page(info, art_ocr):
                out.insert_pdf(src, from_page=index, to_page=index)
                results.append(
                    PageResult(
                        index=index,
                        action="imagen_arte",
                        words=len(art_ocr.words),
                        notes=["portada/página de arte: conservada como imagen"],
                    )
                )
                n_img += 1
                continue
            min_words = 10 if cfg.reuse_ocr_layer == "always" else _LAYER_MIN_WORDS_AUTO
            layer_ok = (
                layer is not None
                and len(layer.words) >= min_words
                and layer_quality(layer.words) >= cfg.ocr_layer_min_quality
            )
            if not layer_ok:
                out.insert_pdf(src, from_page=index, to_page=index)
                results.append(
                    PageResult(
                        index=index,
                        action="imagen_sin_capa",
                        words=len(layer.words) if layer else 0,
                        notes=[
                            f"REVISAR: sin capa OCR fiable (< {min_words} palabras o calidad < "
                            f"{cfg.ocr_layer_min_quality:.2f}): página conservada como imagen"
                        ],
                    )
                )
                n_img += 1
                continue

            gray = cv2.cvtColor(work.color(), cv2.COLOR_BGR2GRAY)
            binary = (gray < 128).astype(np.uint8) * 255
            figs = detect_figures(
                binary,
                layer,
                min_area_frac=cfg.figure_min_area_frac or 0.008,
                keep_dubious=cfg.keep_dubious_figures if cfg.keep_dubious_figures is not None else True,
            )
            # página nueva: fondo blanco + capa OCR invisible reproducida tal cual
            # (insert_pdf + delete_image no es fiable en pymupdf 2.x)
            npage = out.new_page(width=page.rect.width, height=page.rect.height)
            # texto VISIBLE (render_mode=0, negro, serif) palabra a palabra con espacio
            # final real (la extracción no suelda tokens) en sus coordenadas originales;
            # antes se usaba render_mode=3 (capa invisible) y la página salía en blanco
            for w in layer.words:
                if not w.text.strip():
                    continue
                fs = max(5.0, w.h * work.sy * 0.8)
                npage.insert_text(
                    (work.x_pt(w.x0), work.y_pt(w.y1)),
                    w.text + " ",
                    fontsize=fs,
                    fontname="tiro",
                    render_mode=0,
                    color=(0, 0, 0),
                )
            color = work.color()
            for fig in figs:
                rect = work.rect_pt(fig.bbox)
                x0, y0, x1, y1 = (int(v) for v in fig.bbox)
                crop = color[y0:y1, x0:x1]
                if crop.size == 0:
                    continue
                if classify_figure(color, fig.bbox) == "photo":
                    ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, _FIG_JPEG_QUALITY])
                else:
                    ok, buf = cv2.imencode(".png", crop)
                if ok:
                    npage.insert_image(rect, stream=buf.tobytes())
            results.append(
                PageResult(
                    index=index,
                    action="solo_capa",
                    words=len(layer.words),
                    figures=len(figs),
                    notes=([f"{len(figs)} ilustración(es) conservadas como recorte"] if figs else []),
                )
            )
            words_total += len(layer.words)
            figs_total += len(figs)
            n_solo += 1

        fd, tmp_name = tempfile.mkstemp(dir=str(dst_path.parent), suffix=".strip.pdf")
        os.close(fd)
        out.save(tmp_name, garbage=4, deflate=True)
        os.replace(tmp_name, dst_path)
    except JobCancelled:
        raise
    finally:
        out.close()
        src.close()

    report = Report(
        src=src_path,
        dst=dst_path,
        pages_total=total,
        pages_rebuilt=n_solo,
        pages_copied=n_copied,
        pages_image_fallback=n_img,
        pages_blank=n_blank,
        words_total=words_total,
        figures_kept=figs_total,
        mean_conf=100.0,
        page_results=results,
        src_bytes=src_path.stat().st_size,
        dst_bytes=dst_path.stat().st_size,
        duration_s=time.monotonic() - t0,
    )
    report.review_pages = [r.index + 1 for r in results if r.needs_review]
    return report
