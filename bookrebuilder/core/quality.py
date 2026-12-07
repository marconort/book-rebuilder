"""Módulo 7 — control de calidad: umbrales de confianza y páginas a revisión.

Si una página tiene confianza insuficiente, es preferible conservarla como
imagen antes que generar texto incorrecto. Las condiciones de SALIDA
(auditoría externa, PR #2: barras fuera de la zona de notas, estilos de
cuerpo por encima del umbral, similitud de tokens contra el propio OCR) ya NO
tiran la página a imagen completa: se reparan IN SITU (las barras no
confirmadas no se dibujan, los estilos excedentes se retiran) y la página
se reconstruye como texto y se marca REVISAR. El fallback a imagen completa
queda reservado a entrada irrecuperable (0 palabras o confianza media muy baja).
"""

from __future__ import annotations

import re
import unicodedata

from .config import JobConfig
from .layout import FOOTNOTE_ZONE_FRAC, LOW_CONF_FLOOR
from .model import OcrPage, PageInfo, PageLayout


def _token(text: str) -> str:
    t = unicodedata.normalize("NFD", text.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^\w]", "", t, flags=re.UNICODE)


def _ordered_token_ratio(ref: list[str], out: list[str]) -> float:
    """Fracción de tokens de ``ref`` presentes en ``out`` en el mismo orden
    (emparejamiento voraz con dos punteros). Si un token no aparece, el puntero
    NO se adelanta hasta el final: los siguientes tokens aún pueden casar."""
    if not ref:
        return 1.0
    j = 0
    matched = 0
    for tok in ref:
        try:
            p = out.index(tok, j)
        except ValueError:
            continue
        matched += 1
        j = p + 1
    return matched / len(ref)


def _token_multiset_ratio(ref: list[str], out: list[str]) -> float:
    """Fracción de tokens de ``ref`` presentes en ``out`` SIN importar el orden
    (intersección de multiconjuntos). La puerta de salida mide PÉRDIDA de
    palabras, no orden de lectura: el orden del layout (bloques/cabeceras) puede
    diferir legítimamente del orden crudo del motor OCR."""
    if not ref:
        return 1.0
    from collections import Counter

    out_counts = Counter(out)
    matched = sum(min(n, out_counts.get(tok, 0)) for tok, n in Counter(ref).items())
    return matched / len(ref)


def _styled_runs(layout: PageLayout) -> list:
    """(evidencia, palabras) de cada tramo con estilo del cuerpo/títulos. La
    evidencia es la inclinación máxima medida en el tramo (0 si no hay medida,
    p. ej. negritas)."""
    runs = []
    for b in layout.blocks:
        for ln in b.lines:
            if ln.kind not in ("body", "title"):
                continue
            cur: list = []
            for w in [*ln.words, None]:
                if w is not None and (w.bold or w.italic):
                    cur.append(w)
                    continue
                if cur:
                    runs.append((max((x.slant or 0.0) for x in cur), cur))
                    cur = []
    return runs


def _styled_span_count(layout: PageLayout) -> int:
    """Número de tramos con estilo (negrita/cursiva) en líneas de cuerpo/título,
    contando RUNS de palabras consecutivas con estilo (igual que los spans que
    emite el renderer y que cuenta la batería verificar_salida.py)."""
    count = 0
    for b in layout.blocks:
        for ln in b.lines:
            if ln.kind not in ("body", "title"):
                continue
            prev_styled = False
            for w in ln.words:
                styled = w.bold or w.italic
                if styled and not prev_styled:
                    count += 1
                prev_styled = styled
    return count


def output_gate_failures(ocr: OcrPage, layout: PageLayout, cfg: JobConfig) -> list[str]:
    """Condiciones de SALIDA que la acción "text" debe cumplir por página.

    Devuelve la lista de fallos (vacía si la página puede reconstruirse como
    texto vectorial sin defectos medibles). La referencia de tokens excluye las
    palabras con confianza < LOW_CONF_FLOOR: son imposibles de colocar
    (build_layout las descarta) y no miden la fidelidad de la colocación.
    """
    fails: list[str] = []
    foot_y = FOOTNOTE_ZONE_FRAC * layout.img_h
    bad_bars = [r for r in layout.rules if (r.bbox[1] + r.bbox[3]) / 2 < foot_y]
    if bad_bars:
        fails.append(f"{len(bad_bars)} barra(s) fuera de la zona de notas")
    styled = _styled_span_count(layout)
    if styled > cfg.out_max_styled_words:
        fails.append(f"{styled} spans con estilo en el cuerpo (umbral {cfg.out_max_styled_words})")
    ref_tokens = [_token(w.text) for w in ocr.words if w.text.strip() and w.conf >= LOW_CONF_FLOOR]
    out_tokens = [_token(w.text) for b in layout.blocks for ln in b.lines for w in ln.words if w.text.strip()]
    if ref_tokens:
        ratio = _token_multiset_ratio(ref_tokens, out_tokens)
        if ratio < cfg.out_min_token_ratio:
            fails.append(f"similitud de tokens vs OCR {ratio:.0%} < {cfg.out_min_token_ratio:.0%}")
    return fails


def repair_output_gates(layout: PageLayout, cfg: JobConfig) -> list[str]:
    """Repara IN SITU los fallos de salida reparables y devuelve notas REVISAR.

    - Barras fuera de la zona de notas: se retiran del layout (una barra no
      confirmada en zona de notas es una barra fabricada; nunca se dibuja).
    - Estilos de cuerpo/título por encima del umbral: se conservan los
      ``out_max_styled_words`` runs de evidencia más fuerte y se quitan los
      demás (un estilo falso es peor que ningún estilo; cabeceras/pies no se
      tocan).
    El fallo de similitud de tokens no es reparable aquí (viene del OCR y del
    refinado); solo se anota.
    """
    notes: list[str] = []
    foot_y = FOOTNOTE_ZONE_FRAC * layout.img_h
    bad_ids = {id(r) for r in layout.rules if (r.bbox[1] + r.bbox[3]) / 2 < foot_y}
    if bad_ids:
        n = len(bad_ids)
        layout.rules = [r for r in layout.rules if id(r) not in bad_ids]
        notes.append(
            f"REVISAR: {n} barra(s) fuera de la zona de notas retirada(s) (no se dibujan barras no confirmadas)"
        )
    styled = _styled_span_count(layout)
    if styled > cfg.out_max_styled_words:
        runs = _styled_runs(layout)
        # se quitan primero los tramos con MENOS evidencia (inclinación medida
        # más baja; negritas sin medida al principio), no los últimos de la página
        runs.sort(key=lambda r: r[0])
        for _, words in runs[: max(0, len(runs) - cfg.out_max_styled_words)]:
            for w in words:
                w.bold = False
                w.italic = False
        notes.append(
            f"REVISAR: {styled} spans con estilo en el cuerpo superaban el umbral "
            f"{cfg.out_max_styled_words}; se conservan los {cfg.out_max_styled_words} de evidencia más fuerte"
        )
    return notes


_ART_PAGE_MIN_DARK_INK = 0.15
_ART_PAGE_MAX_WORDS = 80


def is_full_art_page(info: PageInfo, ocr: OcrPage) -> bool:
    """Portada o página plena de arte (D15): imagen que cubre la página con
    TINTA OSCURA densa (arte real, no el tinte/ruido del papel) y poco texto.
    No se reconstruye tipográficamente: el arte, el color y la maquetación
    valen más que el texto suelto que el OCR pueda leer sobre ellos. Se
    conserva como imagen re-optimizada.

    La tinta oscura (< 80) separa con margen amplio el arte de página completa
    (~0,27 en la portada real medida) del texto impreso (~0,03-0,05) y del
    tinte/ruido del escaneo (~0,006), que no debe disparar el detector.
    Limitación conocida: una portada de fondo blanco con arte color claro y
    escaso puede quedar fuera y reconstruirse como texto (falso negativo
    aceptable: el criterio conservador prefiere eso a tirar páginas de texto
    a imagen).
    """
    if not info.image_covers_page:
        return False
    if info.dark_ink_fraction < _ART_PAGE_MIN_DARK_INK:
        return False
    return len(ocr.words) <= _ART_PAGE_MAX_WORDS


def evaluate_page(
    ocr: OcrPage, info: PageInfo, cfg: JobConfig, layout: PageLayout | None = None
) -> tuple[str, list[str]]:
    """Decide la acción para una página: 'text', 'image_fallback' o 'blank'.

    Devuelve (acción, notas). Las notas que empiezan por 'REVISAR' marcan la
    página para el informe final. Si se pasa ``layout``, los fallos de las
    condiciones de salida de ``output_gate_failures`` se reparan in situ con
    ``repair_output_gates`` y la página se reconstruye como texto igualmente
    (marcada REVISAR): el fallback a imagen completa queda solo para entrada
    irrecuperable (0 palabras o confianza media bajo el umbral).
    """
    if info.is_blank:
        return "blank", []
    if is_full_art_page(info, ocr):
        return "image_fallback", [
            "portada o página plena de arte: conservada como imagen (sin reconstrucción tipográfica)"
        ]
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
            f"REVISAR: {low_ratio:.0%} de palabras con confianza < {cfg.min_word_conf:.0f} "
            f"(umbral {cfg.page_low_conf_ratio:.0%}); se reconstruye como texto y se marca para revisión"
        )
    if mean < cfg.page_min_conf + 10:
        notes.append(f"confianza media baja ({mean:.1f})")
    if layout is not None:
        fails = output_gate_failures(ocr, layout, cfg)
        if fails:
            notes.extend(repair_output_gates(layout, cfg))
            for f in fails:
                if "tokens" in f:
                    notes.append(f"REVISAR: {f}; la página se reconstruye como texto y se marca para revisión")
    return "text", notes
