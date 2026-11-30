"""Pipeline del motor — compartido por CLI y GUI.

Orquesta por página: análisis -> imagen -> limpieza -> OCR (en paralelo con
prefetch) -> layout -> figuras -> evaluación de calidad -> reconstrucción o
conservación como imagen -> escritura del PDF de salida. El archivo original
nunca se modifica: la salida se escribe en un temporal y se mueve al destino.
"""

from __future__ import annotations

import contextlib
import os
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pymupdf

from .config import JobConfig
from .figures import detect_figures
from .fonts import resolve_font_set
from .image_clean import clean_image
from .layout import build_layout
from .model import PageResult, Report
from .ocr import get_engine
from .pdf_analyzer import analyze_document
from .quality import evaluate_page
from .rebuild import FontCache, insert_fallback_image, new_output_page, rebuild_page
from .renderer import ensure_min_dpi, render_page


def _progress(progress_cb, phase: str, current: int, total: int, message: str) -> None:
    if progress_cb is not None:
        progress_cb(phase, current, total, message)


def run_job(cfg: JobConfig, progress_cb=None) -> Report:
    """Ejecuta un trabajo de reconstrucción completo y devuelve el informe."""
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

        engine = get_engine(cfg.engine)
        fontset = resolve_font_set(cfg.font, cfg.extra_font_dirs)
        headings = resolve_font_set(cfg.font_headings, cfg.extra_font_dirs) if cfg.font_headings else None
        cache = FontCache(fontset, headings)

        results: list[PageResult] = []
        workers = max(1, cfg.workers)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending: dict[int, tuple] = {}

            def submit(index: int) -> None:
                info = infos[index]
                img = ensure_min_dpi(render_page(src, index, dpi=cfg.dpi), min_dpi=300.0)
                cleaned = clean_image(img.img)
                future = pool.submit(engine.run, cleaned.gray, cfg.language)
                pending[index] = (info, img, cleaned, future)

            for index in range(total):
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
                w_info, img, cleaned, future = pending.pop(index)
                try:
                    ocr = future.result()
                except Exception as exc:
                    new_output_page(out, src[index])
                    insert_fallback_image(out[-1], img, cfg.image_quality)
                    results.append(
                        PageResult(index=index, action="image_fallback", notes=[f"REVISAR: error de OCR: {exc}"])
                    )
                    img.pack()
                    continue

                layout = build_layout(ocr, cleaned.binary, min_conf=cfg.min_word_conf)
                figures = (
                    detect_figures(
                        cleaned.binary,
                        ocr,
                        min_area_frac=cfg.figure_min_area_frac,
                        keep_dubious=cfg.keep_dubious_figures,
                    )
                    if cfg.keep_figures
                    else []
                )
                action, notes = evaluate_page(ocr, w_info, cfg)
                img.pack()

                _progress(progress_cb, "reconstrucción", page_no, total, f"Reconstruyendo página {page_no}/{total}")
                if action == "text":
                    res = rebuild_page(out, src[index], img, layout, figures, cache, cfg, ocr)
                    res.notes.extend(notes)
                else:
                    page = new_output_page(out, src[index])
                    insert_fallback_image(page, img, cfg.image_quality)
                    res = PageResult(
                        index=index,
                        action="image_fallback",
                        words=len(ocr.words),
                        mean_conf=ocr.mean_conf,
                        notes=notes,
                    )
                results.append(res)

        _progress(progress_cb, "guardado", total, total, "Guardando PDF de salida")
        fd, tmp_name = tempfile.mkstemp(prefix="bookrebuilder_", suffix=".pdf", dir=str(dst_path.parent))
        os.close(fd)
        try:
            out.save(tmp_name, garbage=4, deflate=True)
            os.replace(tmp_name, dst_path)
        except Exception:
            with contextlib.suppress(OSError):
                os.unlink(tmp_name)
            raise
    finally:
        out.close()
        src.close()

    report = Report(src=src_path, dst=dst_path, pages_total=total)
    report.src_bytes = src_path.stat().st_size
    report.dst_bytes = dst_path.stat().st_size
    report.duration_s = time.monotonic() - t0
    report.page_results = results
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
