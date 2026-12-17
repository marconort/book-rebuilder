"""Interfaz de línea de comandos de BookRebuilder.

Ejemplos:
    bookrebuilder libro.pdf -o libro-reconstruido.pdf
    bookrebuilder libro.pdf -o out.pdf --language spa --font "EB Garamond"
    bookrebuilder libro.pdf -o out.pdf --mode aggressive --quality high
    bookrebuilder libro.pdf -o out.pdf --pages 1-50 --preview
    bookrebuilder carpeta/ -o salidas/ --batch

Códigos de salida: 0 = correcto, 1 = algunas páginas fallaron, 2 = error grave.
"""

from __future__ import annotations

import argparse
import contextlib
import logging
import sys
from pathlib import Path

from . import __version__
from .core.config import FONT_AUTO_MODES, MODES, QUALITY_PRESETS, JobConfig, parse_page_range
from .core.ocr import engine_available
from .core.pipeline import JobCancelled, run_job
from .core.progress import EtaEstimator

log = logging.getLogger("bookrebuilder")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="bookrebuilder",
        description="Reconstruye libros escaneados (PDF de imágenes) como PDF con texto vectorial real, "
        "conservando dimensiones, número de páginas y la geometría original de cada página.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Ejemplos:\n"
        "  bookrebuilder libro.pdf -o libro-reconstruido.pdf\n"
        '  bookrebuilder libro.pdf -o out.pdf --language spa --font "EB Garamond"\n'
        "  bookrebuilder libro.pdf -o out.pdf --mode aggressive --quality high\n"
        "  bookrebuilder libro.pdf -o out.pdf --pages 1-50 --preview\n"
        "  bookrebuilder carpeta/ -o salidas/ --batch\n",
    )
    p.add_argument("input", type=Path, help="PDF escaneado de entrada (o carpeta con --batch)")
    p.add_argument("-o", "--output", type=Path, default=None, help="PDF de salida (o carpeta con --batch)")
    p.add_argument("--language", "-l", default="spa", help="Idioma(s) del OCR, estilo Tesseract (defecto: spa)")
    p.add_argument(
        "--engine",
        default="auto",
        choices=["auto", "tesseract", "rapidocr", "ocrmypdf"],
        help="Motor OCR (defecto: auto = tesseract si está instalado, si no rapidocr; "
        "ocrmypdf reutiliza el preprocesado de ocrmypdf y extrae su capa con coordenadas)",
    )
    p.add_argument("--font", default=None, help='Fuente serif global, p. ej. "EB Garamond"')
    p.add_argument("--font-headings", default=None, help="Fuente para títulos (opcional)")
    p.add_argument(
        "--font-auto",
        default="document",
        choices=list(FONT_AUTO_MODES),
        help="Elección de familia por métrica de tinta frente a las cajas OCR: document = una familia para todo "
        "el libro (defecto), page = además permite cambiar en páginas claramente distintas, off = cadena por "
        "defecto. --font fija la familia de cuerpo; el tamaño se mide igualmente por métrica",
    )
    p.add_argument(
        "--font-candidates",
        default=None,
        help='Familias candidatas adicionales separadas por comas, p. ej. "Minion Pro,Sabon"',
    )
    p.add_argument(
        "--font-dir",
        action="append",
        type=Path,
        default=None,
        help="Directorio adicional de fuentes (repetible)",
    )
    p.add_argument(
        "--mode", default="balanced", choices=list(MODES), help="Nivel de reconstrucción (defecto: balanced)"
    )
    p.add_argument(
        "--quality", default="medium", choices=list(QUALITY_PRESETS), help="Calidad de imágenes (defecto: medium)"
    )
    p.add_argument("--pages", "-n", default=None, help="Páginas a procesar, estilo impresora: 1,3-5,10-20")
    p.add_argument("--dpi", type=int, default=300, help="DPI de renderizado si no hay imagen embebida (defecto: 300)")
    p.add_argument(
        "--ocr-dpi",
        type=int,
        default=300,
        help="DPI al que se reescala la imagen para el OCR (defecto: 300; bajar a 200-250 acelera a costa de precisión)",
    )
    p.add_argument(
        "--placement", default="line", choices=["line", "word", "block"], help="Colocación del texto (defecto: line)"
    )
    p.add_argument("--min-confidence", type=float, default=None, help="Confianza mínima por palabra OCR")
    p.add_argument("--page-min-confidence", type=float, default=None, help="Confianza media mínima por página")
    p.add_argument("--no-figures", action="store_true", help="No conservar ilustraciones detectadas")
    p.add_argument(
        "--reuse-ocr-layer",
        choices=("auto", "always", "never"),
        default="auto",
        help="Reutilizar la capa OCR invisible existente (p. ej. ocrmypdf) en vez de re-OCRear "
        "la imagen: auto = reutiliza si la capa tiene >= 30 palabras y calidad >= --ocr-layer-min-quality (defecto)",
    )
    p.add_argument(
        "--ocr-layer-min-quality",
        type=float,
        default=0.80,
        help="Calidad mínima (0..1) de una capa OCR existente para reutilizarla; si es menor, "
        "se re-OCRea la imagen con el motor elegido (defecto: 0.80)",
    )
    p.add_argument("--preview", action="store_true", help="Genera vista previa comparativa (PNG lado a lado)")
    p.add_argument("--preview-pages", type=int, default=5, help="Cuántas páginas incluir en la vista previa")
    p.add_argument(
        "--workers",
        "-j",
        type=int,
        default=0,
        help="Hilos de OCR en paralelo (defecto: 0 = número de núcleos, máx. 16)",
    )
    p.add_argument("--config", type=Path, default=None, help="Archivo de configuración TOML opcional")
    p.add_argument(
        "--solo-capa-ocr",
        action="store_true",
        help="Modo solo-capa-ocr: conserva la capa OCR invisible existente y elimina la imagen "
        "de escaneo (fondo blanco); portadas, arte e ilustraciones se conservan como imagen. "
        "Mucho más ligero que la reconstrucción, a costa de la tipografía original",
    )
    p.add_argument("--batch", action="store_true", help="Tratar la entrada como carpeta de PDFs")
    p.add_argument("--overwrite", action="store_true", help="Sobrescribir la salida si existe")
    p.add_argument("--keep-temp", action="store_true", help="No usar temporales (depuración)")
    p.add_argument("-v", "--verbose", action="count", default=0, help="-v INFO, -vv DEBUG")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def _progress_bar(
    phase: str, current: int, total: int, message: str, eta_est: EtaEstimator, bar_width: int = 32
) -> None:
    """Barra de progreso con ETA suavizada (``core.progress.EtaEstimator``,
    compartida con la GUI)."""
    pct = current / total if total else 0
    filled = int(bar_width * pct)
    bar = "█" * filled + "░" * (bar_width - filled)
    elapsed, eta = eta_est.update(current, total)
    sys.stderr.write(f"\r[{bar}] {pct:6.1%} {phase:<14} {message:<40} {elapsed:5.1f}s ETA {eta:5.0f}s ")
    sys.stderr.flush()
    if current >= total and phase == "guardado":
        sys.stderr.write("\n")


def _make_preview(src_path: Path, dst_path: Path, out_dir: Path, n_pages: int) -> int:
    """Genera PNG lado a lado (original | reconstruido) para las primeras páginas."""
    import pymupdf
    from PIL import Image

    out_dir.mkdir(parents=True, exist_ok=True)
    src = pymupdf.open(src_path)
    dst = pymupdf.open(dst_path)
    count = 0
    for i in range(min(n_pages, src.page_count, dst.page_count)):
        pix_a = src[i].get_pixmap(dpi=100, colorspace=pymupdf.csRGB)
        pix_b = dst[i].get_pixmap(dpi=100, colorspace=pymupdf.csRGB)
        img_a = Image.frombytes("RGB", (pix_a.width, pix_a.height), pix_a.samples)
        img_b = Image.frombytes("RGB", (pix_b.width, pix_b.height), pix_b.samples)
        w = img_a.width + img_b.width + 10
        h = max(img_a.height, img_b.height)
        canvas = Image.new("RGB", (w, h), (200, 200, 200))
        canvas.paste(img_a, (0, 0))
        canvas.paste(img_b, (img_a.width + 10, 0))
        canvas.save(out_dir / f"pagina-{i + 1:03d}-original-vs-reconstruida.png")
        count += 1
    src.close()
    dst.close()
    return count


def _split_families(spec: str | None) -> tuple[str, ...] | None:
    if not spec:
        return None
    return tuple(f.strip() for f in spec.split(",") if f.strip()) or None


def _job_from_args(args: argparse.Namespace, input_path: Path, output_path: Path | None) -> JobConfig:
    if args.config is not None:
        cfg = JobConfig.from_toml(
            args.config,
            input_path=input_path,
            output_path=output_path,
            language=args.language if args.language != "spa" else None,
            engine=args.engine if args.engine != "auto" else None,
            font=args.font,
            font_headings=args.font_headings,
            font_auto=args.font_auto if args.font_auto != "document" else None,
            font_candidates=_split_families(args.font_candidates),
            extra_font_dirs=tuple(args.font_dir) if args.font_dir else None,
            reuse_ocr_layer=args.reuse_ocr_layer if args.reuse_ocr_layer != "auto" else None,
            ocr_layer_min_quality=args.ocr_layer_min_quality if args.ocr_layer_min_quality != 0.80 else None,
            preview_pages=args.preview_pages if args.preview_pages != 5 else None,
            mode=args.mode if args.mode != "balanced" else None,
            quality=args.quality if args.quality != "medium" else None,
            pages=parse_page_range(args.pages) if args.pages else None,
            dpi=args.dpi if args.dpi != 300 else None,
            ocr_dpi=args.ocr_dpi if args.ocr_dpi != 300 else None,
            placement=args.placement if args.placement != "line" else None,
            min_word_conf=args.min_confidence,
            page_min_conf=args.page_min_confidence,
            keep_figures=False if args.no_figures else None,
            preview=args.preview or None,
            workers=args.workers if args.workers != 0 else None,
            overwrite=args.overwrite or None,
        )
        return cfg
    pages = parse_page_range(args.pages) if args.pages else None
    return JobConfig(
        input_path=input_path,
        output_path=output_path,
        language=args.language,
        engine=args.engine,
        font=args.font,
        font_headings=args.font_headings,
        font_auto=args.font_auto,
        font_candidates=_split_families(args.font_candidates) or (),
        extra_font_dirs=tuple(args.font_dir or ()),
        mode=args.mode,
        quality=args.quality,
        pages=pages,
        dpi=args.dpi,
        ocr_dpi=args.ocr_dpi,
        placement=args.placement,
        keep_figures=not args.no_figures,
        min_word_conf=args.min_confidence,
        page_min_conf=args.page_min_confidence,
        preview=args.preview,
        preview_pages=args.preview_pages,
        reuse_ocr_layer=args.reuse_ocr_layer,
        strip_ocr_layer=args.solo_capa_ocr,
        ocr_layer_min_quality=args.ocr_layer_min_quality,
        workers=args.workers,
        overwrite=args.overwrite,
        keep_temp=args.keep_temp,
    )


def write_sidecar(report) -> Path:
    """Escribe ``<salida>.informe.txt`` con el informe y las notas por página."""
    sidecar = Path(report.dst).with_name(Path(report.dst).stem + ".informe.txt")
    sidecar.write_text(report.detail_text(), encoding="utf-8")
    return sidecar


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    level = logging.WARNING if args.verbose == 0 else (logging.INFO if args.verbose == 1 else logging.DEBUG)
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s")

    input_path: Path = args.input
    if not input_path.exists():
        print(f"error: no existe {input_path}", file=sys.stderr)
        return 2

    if args.batch or input_path.is_dir():
        if not input_path.is_dir():
            print("error: --batch requiere una carpeta de entrada", file=sys.stderr)
            return 2
        out_root = args.output
        if out_root is None:
            print("error: con --batch hay que indicar -o <carpeta de salida>", file=sys.stderr)
            return 2
        pdfs = sorted(p for p in input_path.rglob("*.pdf") if p.is_file())
        if not pdfs:
            print(f"error: no se encontraron PDFs en {input_path}", file=sys.stderr)
            return 2
        print(f"Lote: {len(pdfs)} PDF(s) -> {out_root}")
        failures = 0
        for pdf in pdfs:
            rel = pdf.relative_to(input_path)
            dst = out_root / rel.with_name(f"{pdf.stem}-reconstruido.pdf")
            cfg = _job_from_args(args, pdf, dst)
            try:
                if cfg.strip_ocr_layer:
                    from .core.strip import run_strip_job

                    report = run_strip_job(cfg)
                else:
                    report = run_job(cfg)
                print(
                    f"  ✓ {rel} -> {dst.relative_to(out_root)}  ({report.reduction_pct:.1f}% reducción, "
                    f"{report.pages_rebuilt}/{report.pages_total} páginas reconstruidas)"
                )
            except Exception as exc:
                failures += 1
                print(f"  ✗ {rel}: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1 if failures else 0

    cfg = _job_from_args(args, input_path, args.output)
    if cfg.engine == "ocrmypdf" and not engine_available("ocrmypdf"):
        print(
            "error: ocrmypdf no está instalado (pip install ocrmypdf; requiere tesseract y ghostscript)",
            file=sys.stderr,
        )
        return 2
    if not engine_available("tesseract") and cfg.engine in ("auto", "tesseract"):
        if engine_available("rapidocr"):
            print(
                "aviso: tesseract no está instalado; se usa rapidocr (instala tesseract para el motor por defecto)",
                file=sys.stderr,
            )
        else:
            print(
                "error: no hay ningún motor OCR disponible (instala tesseract, ocrmypdf o pip install bookrebuilder[rapidocr])",
                file=sys.stderr,
            )
            return 2
    try:
        eta_est = EtaEstimator()

        def on_progress(phase, current, total, message):
            _progress_bar(phase, current, total, message, eta_est)

        if cfg.strip_ocr_layer:
            from .core.strip import run_strip_job

            report = run_strip_job(cfg, progress_cb=on_progress)
        else:
            report = run_job(cfg, progress_cb=on_progress)
    except JobCancelled as exc:
        print(f"\n{exc}", file=sys.stderr)
        return 2
    except (FileNotFoundError, FileExistsError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        log.debug("traza completa", exc_info=True)
        print(f"error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    print()
    print(report.to_text())
    with contextlib.suppress(OSError):
        write_sidecar(report)
    if args.preview:
        out_dir = (
            Path(cfg.resolved().output_path)
            .with_suffix("")
            .with_name(Path(cfg.resolved().output_path).stem + "-vista-previa")
        )
        n = _make_preview(report.src, report.dst, out_dir, args.preview_pages)
        print(f"Vista previa: {n} página(s) en {out_dir}/ (original | reconstruida)")
    if report.pages_failed:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
