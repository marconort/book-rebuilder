"""Benchmark: mide el tiempo de reconstrucción de las primeras N páginas.

Uso:
    python examples/benchmark.py libro.pdf [--pages 30] [--workers 4] [--ocr-dpi 300]
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.pipeline import run_job


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("input", type=Path)
    ap.add_argument("--pages", type=int, default=30, help="número de páginas a procesar (desde la 1)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--ocr-dpi", type=int, default=300)
    ap.add_argument("--mode", default="balanced")
    args = ap.parse_args()

    out = Path("/tmp/benchmark-out.pdf")
    cfg = JobConfig(
        input_path=args.input,
        output_path=out,
        engine="auto",
        language="spa",
        mode=args.mode,
        pages=set(range(1, args.pages + 1)),
        workers=args.workers,
        ocr_dpi=args.ocr_dpi,
        overwrite=True,
    )
    t0 = time.monotonic()
    rep = run_job(cfg)
    wall = time.monotonic() - t0
    n = rep.pages_rebuilt
    print(
        f"\nBenchmark: {n} páginas reconstruidas en {wall:.1f}s "
        f"({wall / max(1, n):.2f} s/página con {args.workers} workers, ocr_dpi={args.ocr_dpi})"
    )
    print(
        f"  tamaño: {rep.src_bytes / 1e6:.1f} MB -> {rep.dst_bytes / 1e6:.1f} MB ({rep.reduction_pct:.1f}% reducción)"
    )
    print(f"  palabras: {rep.words_total}, confianza media: {rep.mean_conf:.1f}, ilustraciones: {rep.figures_kept}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
