"""Plantillas de cabecera por paridad (PR #2, paso 4).

Los running heads de un libro son predecibles y alternan por paridad (p. ej.
pares "N La doctrina del shock", impares "Agradecimientos N"). Se hace una
pasada barata de OCR sobre la franja superior (y < 12 %) de unas pocas páginas,
se vota la plantilla mayoritaria por paridad (dígitos -> N) y se calcula el
offset como mediana(número de cabecera - índice de página).

En el bucle principal, una cabecera que no case con la plantilla mayoritaria de
su paridad cae a imagen (región), salvo que la re-OCR la respalde; si la forma
casa pero el número no, se reconstruye con la plantilla y el número esperado
(índice + offset). Sin quórum, la cabecera dudosa cae a imagen.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from statistics import median

from .model import Block, Line, PageLayout, RawWord

MIN_SAMPLES = 4
QUORUM_MIN_VOTES = 2
QUORUM_FRAC = 0.5
MAX_SAMPLES = 8
_TITLE_RATIO = 1.35


def sin_tildes(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", s).lower()


def plantilla(text: str) -> str:
    """Plantilla de una cabecera: sin tildes, minúsculas y dígitos -> N."""
    return sin_tildes(re.sub(r"\d+", "N", text.strip()))


def _tokens(text: str) -> list[str]:
    """Tokens de palabra reales: [^\\W_]+ descarta puntuación y guiones bajos
    sueltos ('~—_—' de un OCR malo no mete token '_')."""
    return re.findall(r"[^\W_]+", sin_tildes(text))


def _shape(text: str) -> str:
    """Forma de la cabecera por tokens ORDENADOS (insensible al orden de lectura
    del OCR): cada token que sea solo dígitos pasa a n y se ignora la puntuación
    pegada ('Agradecimientos 1/' -> 'agradecimientos n')."""
    return " ".join(sorted("n" if tok.isdigit() else tok for tok in _tokens(text)))


_JUNK_CHARS = set("~=^°|\\/_")


def _clean_text(text: str) -> str:
    """Limpia la basura del OCR en cabeceras ('~=', '_' suelto, '1/') conservando
    los tokens con caracteres alfanuméricos y la puntuación normal ('—')."""
    cleaned = "".join(ch for ch in text if ch not in _JUNK_CHARS)
    return " ".join(cleaned.split())


def _fix_number_text(text: str, expected: int) -> str:
    """Sustituye el token con dígitos por el número esperado, conservando el resto
    del texto original ('Agradecimientos 1/' -> 'Agradecimientos 17')."""
    return " ".join(str(expected) if re.search(r"\d", tok) else tok for tok in text.split())


def first_number(text: str) -> str:
    m = re.search(r"\d+", text)
    return m.group(0) if m else ""


@dataclass
class HeaderModel:
    """Plantillas de cabecera por paridad (índice % 2) + offset de numeración.

    ``templates`` guarda la FORMA (tokens ordenados, dígitos->n) para comparar;
    ``raw`` guarda el texto crudo más votado (en orden de lectura) para
    reconstruir cabeceras limpias (quita la basura del OCR como '~=')."""

    templates: dict[int, str] = field(default_factory=dict)
    raw: dict[int, str] = field(default_factory=dict)
    offsets: dict[int, int] = field(default_factory=dict)
    votes: dict[int, int] = field(default_factory=dict)

    def expected_number(self, index: int) -> int | None:
        off = self.offsets.get(index % 2)
        return None if off is None else index + off

    def shape_matches(self, index: int, text: str) -> bool:
        tmpl = self.templates.get(index % 2)
        return tmpl is not None and _shape(text) == tmpl

    def number_matches(self, index: int, text: str) -> bool:
        exp = self.expected_number(index)
        return exp is not None and first_number(text) == str(exp)

    def check(self, index: int, text: str) -> str:
        """'ok' si casa con la plantilla (forma y, si la hay, número); 'fix_number'
        si la forma casa pero el número no; 'mismatch' si no casa con la plantilla."""
        tmpl = self.templates.get(index % 2)
        if tmpl is None:
            return "no_quorum"
        if not self.shape_matches(index, text):
            return "mismatch"
        if "n" in tmpl and not self.number_matches(index, text):
            return "fix_number"
        return "ok"


def build_header_model(samples: list[tuple[int, str]]) -> HeaderModel | None:
    """Construye el modelo a partir de muestras (índice de página, texto de cabecera).

    Voto por mayoría SEPARADO por paridad: la plantilla gana si tiene al menos
    ``QUORUM_MIN_VOTES`` votos y al menos ``QUORUM_FRAC`` de las muestras de su
    paridad. Devuelve None si no hay ``MIN_SAMPLES`` muestras en total.
    """
    samples = [(i, t) for i, t in samples if t.strip()]
    if len(samples) < MIN_SAMPLES:
        return None
    model = HeaderModel()
    by_parity: dict[int, list[tuple[int, str]]] = {0: [], 1: []}
    for idx, txt in samples:
        by_parity[idx % 2].append((idx, txt))
    for parity, items in by_parity.items():
        if not items:
            continue
        counts = Counter(_shape(txt) for _, txt in items)
        tmpl, votes = counts.most_common(1)[0]
        if votes < QUORUM_MIN_VOTES or votes <= QUORUM_FRAC * len(items):
            continue
        model.templates[parity] = tmpl
        model.votes[parity] = votes
        raw_counts = Counter(" ".join(txt.split()) for _, txt in items if _shape(txt) == tmpl)
        if raw_counts:
            model.raw[parity] = raw_counts.most_common(1)[0][0]
        offs = [int(first_number(txt)) - idx for idx, txt in items if first_number(txt)]
        if offs:
            model.offsets[parity] = int(median(offs))
    return model


def _replace_words(line: Line, text: str) -> None:
    """Sustituye las palabras de la línea por una única palabra con ``text``,
    conservando bbox, baseline y estilo de línea."""
    x0, y0, x1, y1 = line.bbox
    line.words = [RawWord(text=text, x0=int(x0), y0=int(y0), x1=int(x1), y1=int(y1), conf=100.0, bold=line.bold)]
    line.needs_refine = False


def apply_header_model(layout: PageLayout, index: int, model: HeaderModel | None, fallback_regions: list) -> list[str]:
    """Valida las cabeceras/números de página de una página contra el modelo.

    - page_number con número != índice+offset -> se corrige al número esperado.
    - header cuya forma no casa con la plantilla de su paridad -> región a imagen.
    - header cuya forma casa pero el número no -> se reconstruye con la plantilla.
    - líneas de tamaño de título dentro de la zona de cabecera no se tocan.
    Devuelve notas para el informe.
    """
    notes: list[str] = []
    if model is None or not model.templates:
        return _sanitize_header_lines(layout, notes)
    body = layout.body_font_px
    for block in layout.blocks:
        for line in block.lines:
            if line.kind == "page_number":
                exp = model.expected_number(index)
                if exp is None:
                    _sanitize_header_lines(_single_block_layout(line), notes)
                    continue
                if first_number(line.text) != str(exp):
                    _replace_words(line, str(exp))
                    notes.append(f"número de página corregido a {exp} (índice + offset)")
                continue
            if line.kind != "header":
                continue
            if body > 0 and line.font_px > body * _TITLE_RATIO:
                continue
            verdict = model.check(index, line.text)
            if verdict == "no_quorum":
                _sanitize_header_lines(_single_block_layout(line), notes)
            elif verdict == "mismatch":
                if line.bbox not in fallback_regions:
                    fallback_regions.append(line.bbox)
                notes.append(
                    f"REVISAR: cabecera {line.text!r} no casa con la plantilla de su paridad "
                    f"({model.templates.get(index % 2)!r}); región conservada como imagen"
                )
            elif verdict in ("ok", "fix_number"):
                exp = model.expected_number(index)
                tmpl = model.templates.get(index % 2, "")
                base = model.raw.get(index % 2) or line.text
                cleaned = _clean_text(base)
                if exp is not None and "n" in tmpl:
                    cleaned = _fix_number_text(cleaned, exp)
                if cleaned and cleaned != line.text:
                    _replace_words(line, cleaned)
                    notes.append(f"cabecera normalizada con la plantilla de su paridad: {cleaned!r}")
    return notes


def _single_block_layout(line: Line) -> PageLayout:
    return PageLayout(blocks=[Block(lines=[line], bbox=line.bbox)], img_w=1, img_h=1, body_font_px=0.0)


def _sanitize_header_lines(layout: PageLayout, notes: list[str]) -> list[str]:
    """Sin plantilla disponible (pocas páginas muestreadas), al menos se limpia
    la basura del OCR ('~=', '_' suelto) de cabeceras, pies y números de página."""
    for block in layout.blocks:
        for line in block.lines:
            if line.kind not in ("header", "footer", "page_number"):
                continue
            cleaned = _clean_text(line.text)
            if line.kind == "page_number":
                digits = "".join(ch for ch in cleaned if ch.isdigit())
                if digits:
                    cleaned = digits
            if cleaned and cleaned != line.text:
                _replace_words(line, cleaned)
                notes.append(f"cabecera limpiada de basura OCR: {cleaned!r}")
    return notes
