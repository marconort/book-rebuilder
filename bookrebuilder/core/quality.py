"""Módulo 7 — control de calidad: umbrales de confianza y páginas a revisión.

Si una página tiene confianza insuficiente, es preferible conservarla como
imagen antes que generar texto incorrecto.
"""

from __future__ import annotations

from .config import JobConfig
from .model import OcrPage, PageInfo


def evaluate_page(ocr: OcrPage, info: PageInfo, cfg: JobConfig) -> tuple[str, list[str]]:
    """Decide la acción para una página: 'text', 'image_fallback' o 'blank'.

    Devuelve (acción, notas). Las notas que empiezan por 'REVISAR' marcan la
    página para el informe final.
    """
    if info.is_blank:
        return "blank", []
    if not ocr.words:
        return "image_fallback", ["REVISAR: la página tiene tinta pero el OCR no encontró texto"]
    mean = ocr.mean_conf
    low_ratio = sum(1 for w in ocr.words if w.conf < cfg.min_word_conf) / len(ocr.words)
    notes: list[str] = []
    if mean < cfg.page_min_conf:
        notes.append(
            f"REVISAR: confianza media {mean:.1f} < umbral {cfg.page_min_conf:.1f}; página conservada como imagen"
        )
        return "image_fallback", notes
    if low_ratio > cfg.page_low_conf_ratio:
        notes.append(
            f"REVISAR: {low_ratio:.0%} de palabras con confianza < {cfg.min_word_conf:.0f}; página conservada como imagen"
        )
        return "image_fallback", notes
    if mean < cfg.page_min_conf + 10:
        notes.append(f"confianza media baja ({mean:.1f})")
    return "text", notes
