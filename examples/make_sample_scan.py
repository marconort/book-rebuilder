"""Genera un PDF "escaneado" de ejemplo para probar BookRebuilder.

Uso:  python examples/make_sample_scan.py salida.pdf
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
from conftest import SAMPLE_PAGES, make_text_pdf, scanify


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "ejemplo-escaneado.pdf")
    tmp_text = out.with_suffix(".texto.pdf")
    make_text_pdf(tmp_text, SAMPLE_PAGES)
    scanify(tmp_text, out, noise_only_page=2)
    tmp_text.unlink()
    print(f"PDF escaneado de ejemplo creado en: {out}")
    print(f"Pruébalo con:  bookrebuilder {out} -o {out.with_suffix('')}-reconstruido.pdf --preview")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
