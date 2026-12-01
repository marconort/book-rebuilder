"""Módulo 7 — control de calidad: umbrales de confianza y páginas a revisión.

Si una página tiene confianza insuficiente, es preferible conservarla como
imagen antes que generar texto incorrecto. Además, la acción "text" exige
condiciones de SALIDA (auditoría externa, PR #2): 0 barras fuera de la zona
de notas, recuento de palabras con estilo dentro del umbral y similitud de
tokens contra el propio OCR de entrada.
"""

from __future__ import annotations

import re
import unicodedata

from .config import JobConfig
from .layout import FOOTNOTE_ZONE_FRAC
from .model import OcrPage, PageInfo, PageLayout


def _token(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w]", "", t, flags=re.UNICODE)


def _ordered_token_ratio(ref: list[str], out: list[str]) -> float:
    """Fracción de tokens de ``ref`` presentes en ``out`` en el mismo orden
    (emparejamiento voraz con dos punteros, O(n+m))."""
    if not ref:
        return 1.0
    j = 0
    matched = 0
    for tok in ref:
        while j < len(out) and out[j] != tok:
            j += 1
        if j < len(out):
            matched += 1
            j += 1
    return matched / len(ref)


def output_gate_failures(ocr: OcrPage, layout: PageLayout, cfg: JobConfig) -> list[str]:
    """Condiciones de SALIDA que la acción "text" debe cumplir por página.

    Devuelve la lista de fallos (vacía si la página puede reconstruirse como
    texto vectorial sin defectos medibles).
    """
    fails: list[str] = []
    foot_y = FOOTNOTE_ZONE_FRAC * layout.img_h
    bad_bars = [r for r in layout.rules if (r.bbox[1] + r.bbox[3]) / 2 < foot_y]
    if bad_bars:
        fails.append(f"{len(bad_bars)} barra(s) fuera de la zona de notas")
    body_words = [w for b in layout.blocks for ln in b.lines if ln.kind in ("body", "title") for w in ln.words]
    styled = [w for w in body_words if w.bold or w.italic]
    allowed = min(cfg.out_max_styled_words, max(1, int(cfg.out_max_styled_ratio * len(body_words))))
    if len(styled) > allowed:
        fails.append(f"{len(styled)} palabras con estilo en el cuerpo (umbral {allowed})")
    ref_tokens = [_token(w.text) for w in ocr.words if w.text.strip()]
    out_tokens = [_token(w.text) for b in layout.blocks for ln in b.lines for w in ln.words if w.text.strip()]
    if ref_tokens:
        ratio = _ordered_token_ratio(ref_tokens, out_tokens)
        if ratio < cfg.out_min_token_ratio:
            fails.append(f"similitud de tokens vs OCR {ratio:.0%} < {cfg.out_min_token_ratio:.0%}")
    return fails


def evaluate_page(
    ocr: OcrPage, info: PageInfo, cfg: JobConfig, layout: PageLayout | None = None
) -> tuple[str, list[str]]:
    """Decide la acción para una página: 'text', 'image_fallback' o 'blank'.

    Devuelve (acción, notas). Las notas que empiezan por 'REVISAR' marcan la
    página para el informe final. Si se pasa ``layout``, la acción "text"
    exige además las condiciones de salida de ``output_gate_failures``.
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
    if layout is not None:
        fails = output_gate_failures(ocr, layout, cfg)
        if fails:
            notes.append(
                "REVISAR: condiciones de salida no cumplidas (" + "; ".join(fails) + "); página conservada como imagen"
            )
            return "image_fallback", notes
    return "text", notes
