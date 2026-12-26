"""Diagnóstico del rescate de tinta no reclamada (R11c): imprime qué ve y por qué rechaza.

Uso (desde la rama de trabajo, con el venv activo):

    python3 examples/debug_rescue.py klein-con_portada.pdf

Imprime, por página: los huecos no reclamados, qué lee el re-OCR a 4x de cada
uno (texto y confianza) y la decisión del árbitro léxico. NO genera salida.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2  # noqa: E402
import pymupdf  # noqa: E402

from bookrebuilder.core import lexicon  # noqa: E402
from bookrebuilder.core.config import JobConfig  # noqa: E402
from bookrebuilder.core.layout import build_layout  # noqa: E402
from bookrebuilder.core.leaders import clip_to_leaders, erase_leaders  # noqa: E402
from bookrebuilder.core.ocr import engine_available, get_engine  # noqa: E402
from bookrebuilder.core.pipeline import (  # noqa: E402
    LOW_CONF_FLOOR,  # noqa: E402
    _prepare_page,
    _refine_region,
)
from bookrebuilder.core.unclaimed import unclaimed_text_regions  # noqa: E402

print("pyspellchecker:", lexicon.available(), "| motor disponible:", end=" ")
for name in ("tesseract", "rapidocr", "paddle"):
    if engine_available(name):
        print(name)
        break


def main(path: str) -> None:
    cfg = JobConfig(input_path=path, output_path="/tmp/_debug.pdf").resolved()
    src = pymupdf.open(path)
    engine = get_engine(cfg.engine)
    print(f"motor: {engine.name} | idioma: {cfg.language} | páginas: {src.page_count}")
    for i in range(src.page_count):
        work, binary_native, scale, gray_ocr = _prepare_page(src, i, cfg)
        ocr = engine.run(gray_ocr, cfg.language)
        if scale > 1.0:
            binary_ocr = cv2.resize(binary_native, None, fx=scale, fy=scale, interpolation=cv2.INTER_NEAREST)
        else:
            binary_ocr = binary_native
        layout = build_layout(
            ocr, binary_ocr, min_conf=cfg.min_word_conf, native_binary=binary_native, native_scale=scale
        )
        gray_uc = cv2.cvtColor(work.color(), cv2.COLOR_BGR2GRAY)
        erase_leaders(gray_uc, work.leaders)
        lost = unclaimed_text_regions(gray_uc, layout, ocr.words, LOW_CONF_FLOOR)
        lost = clip_to_leaders(lost, work.leaders)
        if not lost:
            continue
        print(f"--- p{i + 1}: {len(lost)} huecos no reclamados")
        lines = [ln for b in layout.blocks for ln in b.lines if ln.words]
        for box in lost:
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            line = next(
                (
                    ln
                    for ln in lines
                    if ln.bbox[1] - 4 <= cy <= ln.bbox[3] + 4 and ln.bbox[0] - 60 <= cx <= ln.bbox[2] + 60
                ),
                None,
            )
            if line is None:
                print(
                    f"  hueco ({cx:.0f},{cy:.0f}) {box[2] - box[0]:.0f}x{box[3] - box[1]:.0f}px: SIN LÍNEA CERCANA -> recorte"
                )
                continue
            words = _refine_region(engine, gray_uc, box, cfg.language, scale=4, psm=7, min_conf=45)
            if not words:
                print(
                    f"  hueco ({cx:.0f},{cy:.0f}) {box[2] - box[0]:.0f}x{box[3] - box[1]:.0f}px: re-OCR vacío (min_conf 45) -> recorte"
                )
                continue
            info = ", ".join(
                f"{w.text!r}({w.conf:.0f},dict={lexicon.recover_word(w.text, w.conf, cfg.language)})" for w in words
            )
            ok = all(lexicon.recover_word(w.text, w.conf, cfg.language) or w.conf >= 85 for w in words)
            print(
                f"  hueco ({cx:.0f},{cy:.0f}) {box[2] - box[0]:.0f}x{box[3] - box[1]:.0f}px: [{info}] -> {'TEXTO' if ok else 'recorte'}"
            )


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "klein-con_portada.pdf")
