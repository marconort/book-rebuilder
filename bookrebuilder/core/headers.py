"""Cabeceras (running heads) validadas y REPARADAS con plantillas del documento.

Auditoría pruebas 14/15 (lo que fallaba con la versión por paridad):
- p3 "12 La doctrina del sboct/sbocé" no se reparaba aunque p6/p8 leían bien
  "shock": la plantilla solo servía para rechazar.
- "Sumario 13" (preliminares) se rechazó contra la plantilla 'del doctrina la n
  shock' de su paridad: la plantilla se infería de cabeceras rotas, con los
  tokens ordenados alfabéticamente, y la paridad salía del ÍNDICE de página
  (un extracto no contiguo la invierte: p4=13, p5=15).
- La limpieza de basura dejó "Agradecimientos 1" (era 17): se perdió un dígito.

Modelo nuevo:
- Las cabeceras de la muestra se AGRUPAN por sus letras (sin tildes, espacios
  ni cifras; similitud >= ``CLUSTER_SIM``) y la posición del número. Cada grupo
  es una sección ("N La doctrina del shock", "Agradecimientos N", "Sumario N").
- Solo es plantilla un grupo CONFIRMADO: >= ``MIN_CONFIRM`` cabeceras.
- Su lectura canónica se vota palabra a palabra (en orden de lectura): la
  mayoría absoluta gana; sin mayoría, la lectura de mayor confianza OCR
  ('shocé' 79 / 'shoct' 12 / 'shock' 90 -> 'shock').
- Número esperado de una página: solo si sus vecinos muestreados con número
  fiable son CONTIGUOS (p6=16 y p8=18 -> p7=17); nunca por paridad de índice.

Al aplicar:
- casa con una plantilla (exacta o cercana) -> se REPARA con la lectura
  canónica y su número (el leído si es limpio, o el esperado);
- no casa con ninguna plantilla y está limpia -> se acepta tal cual ("Sumario
  13" no se rechaza por no parecerse a otra sección);
- no casa y está sucia -> se limpia si eso no pierde dígitos; si no, imagen y
  REVISAR (criterio conservador).
- Regla dura: un texto limpio con MENOS dígitos que el original no se acepta
  (salvo que el número lo ponga la secuencia esperada).
"""

from __future__ import annotations

import difflib
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field

from .model import Block, Line, PageLayout, RawWord

MIN_SAMPLES = 4
MAX_SAMPLES = 8
MIN_CONFIRM = 2
CLUSTER_SIM = 0.75
MIN_WORD_CONF = 60.0
NUMBER_MIN_CONF = 80.0
PLAUSIBLE_MIN_CONF = 30.0
_TITLE_RATIO = 1.35
_JUNK_CHARS = set("~=^°|\\/_")


def sin_tildes(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", s).lower()


def plantilla(text: str) -> str:
    """Plantilla legible de una cabecera: sin tildes, minúsculas y dígitos -> N."""
    return sin_tildes(re.sub(r"\d+", "N", " ".join(text.split())))


def first_number(text: str) -> str:
    m = re.search(r"\d+", text)
    return m.group(0) if m else ""


def _letters(text: str) -> str:
    """Clave de agrupación: solo letras, sin tildes ni espacios ('22 Ladoctrina
    del shock' y '16 La doctrina del shock' dan la misma clave)."""
    return re.sub(r"[^a-zñ]", "", sin_tildes(text))


def _num_pos(text: str) -> str:
    toks = text.split()
    if not toks or not any(ch.isdigit() for ch in text):
        return "none"
    if any(ch.isdigit() for ch in toks[0]):
        return "pre"
    if any(ch.isdigit() for ch in toks[-1]):
        return "post"
    return "mid"


def _clean_text(text: str) -> str:
    """Quita basura del OCR ('~=', '_' suelto) y espacios dobles."""
    cleaned = "".join(ch for ch in text if ch not in _JUNK_CHARS)
    return " ".join(cleaned.split())


def _digits(text: str) -> int:
    return sum(ch.isdigit() for ch in text)


def _is_number_token(tok: str) -> bool:
    return bool(re.fullmatch(r"\d+", tok))


@dataclass
class Template:
    """Plantilla de una sección de cabeceras confirmada por repetición."""

    tokens: list[str]  # lectura canónica; '{n}' marca el número
    letters: str
    num_pos: str
    count: int

    def render(self, number: str | None) -> str | None:
        if "{n}" in self.tokens and not number:
            return None
        return " ".join(number if t == "{n}" else t for t in self.tokens)

    @property
    def shape(self) -> str:
        return plantilla(" ".join("0" if t == "{n}" else t for t in self.tokens))


@dataclass
class HeaderModel:
    """Plantillas confirmadas + números fiables de cabecera por índice de página."""

    sections: list[Template] = field(default_factory=list)
    numbers: dict[int, int] = field(default_factory=dict)

    @property
    def templates(self) -> dict[int, str]:
        """Compatibilidad: plantillas legibles numeradas."""
        return {k: t.shape for k, t in enumerate(self.sections)}

    def expected_number(self, index: int) -> int | None:
        """Número esperado por la secuencia: los vecinos muestreados más próximos
        a ambos lados (sin contar la propia página) deben ser contiguos."""
        prev = [i for i in self.numbers if i < index]
        nxt = [i for i in self.numbers if i > index]
        if not prev or not nxt:
            return None
        a, b = max(prev), min(nxt)
        if self.numbers[b] - self.numbers[a] != b - a:
            return None
        return self.numbers[a] + (index - a)

    def plausible(self, index: int, number: int) -> bool:
        """¿Cabe ``number`` en la página ``index`` dados los números fiables de
        las páginas muestreadas más próximas? (como mínimo una página más que el
        anterior y una menos que el siguiente; los extractos pueden saltar páginas)."""
        prev = [i for i in self.numbers if i < index]
        nxt = [i for i in self.numbers if i > index]
        if not prev and not nxt:
            return False
        if prev:
            a = max(prev)
            if number < self.numbers[a] + (index - a):
                return False
        if nxt:
            b = min(nxt)
            if number > self.numbers[b] - (b - index):
                return False
        return True

    def match(self, text: str) -> Template | None:
        letters = _letters(text)
        if not letters:
            return None
        pos = _num_pos(text)
        best, best_r = None, 0.0
        for t in self.sections:
            r = difflib.SequenceMatcher(a=letters, b=t.letters, autojunk=False).ratio()
            if (pos == t.num_pos or r >= 0.9) and r >= CLUSTER_SIM and r > best_r:
                best, best_r = t, r
        return best


def _canonical_tokens(members: list[list[tuple[str, float]]]) -> list[str] | None:
    lengths = Counter(len(m) for m in members)
    n, _ = lengths.most_common(1)[0]
    rows = [m for m in members if len(m) == n]
    out = []
    for k in range(n):
        col = [row[k] for row in rows]
        if all(_is_number_token(t) for t, _ in col) or sum(_is_number_token(t) for t, _ in col) > len(col) / 2:
            out.append("{n}")
            continue
        texts = Counter(t for t, _ in col)
        top, votes = texts.most_common(1)[0]
        if votes > len(col) / 2:
            out.append(top)
        else:
            out.append(max(col, key=lambda tc: tc[1])[0])
    return out


def build_header_model(samples) -> HeaderModel | None:
    """Modelo a partir de muestras ``(índice, texto)`` o ``(índice, [(palabra,
    conf), ...])``. None si no hay al menos ``MIN_CONFIRM`` cabeceras."""
    norm: list[tuple[int, list[tuple[str, float]]]] = []
    for idx, hdr in samples:
        if isinstance(hdr, str):
            words = [(t, 100.0) for t in _clean_text(hdr).split()]
        else:
            words = [(_clean_text(t), float(c)) for t, c in hdr if _clean_text(t)]
        if words:
            norm.append((idx, words))
    if len(norm) < MIN_CONFIRM:
        return None
    model = HeaderModel()
    clusters: list[dict] = []
    for idx, words in norm:
        text = " ".join(t for t, _ in words)
        letters, pos = _letters(text), _num_pos(text)
        if not letters:
            continue
        home = None
        for c in clusters:
            r = difflib.SequenceMatcher(a=letters, b=c["letters"], autojunk=False).ratio()
            if r >= CLUSTER_SIM and (pos == c["pos"] or r >= 0.9):
                home = c
                break
        if home is None:
            home = {"letters": letters, "pos": pos, "members": []}
            clusters.append(home)
        home["members"].append(words)
        for t, c in words:
            if _is_number_token(t) and c >= NUMBER_MIN_CONF:
                model.numbers[idx] = int(t)
                break
    for c in clusters:
        if len(c["members"]) < MIN_CONFIRM:
            continue
        tokens = _canonical_tokens(c["members"])
        if not tokens:
            continue
        canon = " ".join(tokens)
        model.sections.append(
            Template(
                tokens=tokens,
                letters=_letters(canon),
                num_pos=_num_pos(canon.replace("{n}", "0")),
                count=len(c["members"]),
            )
        )
    return model


def _replace_words(line: Line, text: str) -> None:
    """Sustituye las palabras de la línea por una única palabra con ``text``,
    conservando bbox, baseline y estilo de línea."""
    x0, y0, x1, y1 = line.bbox
    line.words = [RawWord(text=text, x0=int(x0), y0=int(y0), x1=int(x1), y1=int(y1), conf=100.0, bold=line.bold)]
    line.needs_refine = False


def _line_number(line: Line, index: int = 0, model: HeaderModel | None = None) -> str | None:
    """Número de la cabecera leído por el OCR si es fiable: token solo de cifras
    (sin basura pegada) con confianza alta, o con confianza media si cae en el
    intervalo que permiten las páginas vecinas; None si no hay o está sucio."""
    for w in line.words:
        if not _is_number_token(w.text.strip()):
            continue
        t = w.text.strip()
        if w.conf >= NUMBER_MIN_CONF:
            return t
        if model is not None and w.conf >= PLAUSIBLE_MIN_CONF and model.plausible(index, int(t)):
            return t
        return None
    return None


def _is_clean(line: Line) -> bool:
    return all(w.conf >= MIN_WORD_CONF for w in line.words) and not any(ch in _JUNK_CHARS for ch in line.text)


def apply_header_model(layout: PageLayout, index: int, model: HeaderModel | None, fallback_regions: list) -> list[str]:
    """Valida, repara o conserva como imagen las cabeceras y folios de una página.
    Devuelve notas para el informe."""
    notes: list[str] = []
    body = layout.body_font_px
    for block in layout.blocks:
        for line in block.lines:
            if line.kind == "page_number":
                _fix_page_number(line, index, model, notes)
                continue
            if line.kind == "footer":
                _clean_footer(line, notes)
                continue
            if line.kind != "header":
                continue
            if line.kind == "header" and body > 0 and line.font_px > body * _TITLE_RATIO:
                continue
            _fix_header(line, index, model, fallback_regions, notes)
    return notes


def _fix_page_number(line: Line, index: int, model: HeaderModel | None, notes: list[str]) -> None:
    exp = model.expected_number(index) if model is not None else None
    if exp is not None and first_number(line.text) != str(exp):
        _replace_words(line, str(exp))
        notes.append(f"número de página corregido a {exp} (secuencia de las páginas vecinas)")
        return
    digits = "".join(ch for ch in _clean_text(line.text) if ch.isdigit())
    if digits and digits != line.text and len(digits) >= _digits(line.text):
        _replace_words(line, digits)
        notes.append(f"número de página limpiado de basura OCR: {digits!r}")


def _fix_header(line: Line, index: int, model: HeaderModel | None, fallback_regions: list, notes: list[str]) -> None:
    original = line.text
    exp = model.expected_number(index) if model is not None else None
    read = _line_number(line, index, model)
    number = str(exp) if exp is not None else read
    tmpl = model.match(original) if model is not None else None
    if tmpl is not None:
        fixed = tmpl.render(number)
        if fixed is None:
            # la sección lleva número y no hay ninguno fiable: no se inventa
            _to_image(line, fallback_regions, notes, f"cabecera {original!r} sin número legible")
            return
        if fixed != original:
            _replace_words(line, fixed)
            notes.append(f"cabecera reparada con la plantilla de su sección: {original!r} -> {fixed!r}")
        return
    cleaned = _clean_text(original)
    if exp is not None and _digits(cleaned) and first_number(cleaned) != str(exp):
        cleaned = re.sub(r"\d+", str(exp), cleaned, count=1)
    if _is_clean(line) and cleaned == " ".join(original.split()):
        if cleaned != original:
            _replace_words(line, cleaned)  # solo espacios dobles
        return
    # un número con basura pegada ('1/', '1/3') puede esconder un dígito mal
    # leído (el '7' de 17): sin secuencia que lo respalde, no se adivina
    dirty_number = any(any(ch.isdigit() for ch in t) and any(ch in _JUNK_CHARS for ch in t) for t in original.split())
    if exp is None and (_digits(cleaned) < _digits(original) or dirty_number):
        _to_image(line, fallback_regions, notes, f"la limpieza de {original!r} podría perder dígitos")
        return
    if all(w.conf >= MIN_WORD_CONF for w in line.words if any(ch.isalpha() for ch in w.text)) and cleaned:
        if cleaned != original:
            _replace_words(line, cleaned)
            notes.append(f"cabecera limpiada de basura OCR: {cleaned!r}")
        return
    _to_image(line, fallback_regions, notes, f"cabecera {original!r} dudosa y sin plantilla que la respalde")


def _clean_footer(line: Line, notes: list[str]) -> None:
    """Pies: solo se limpia la basura, y nunca a costa de dígitos."""
    cleaned = _clean_text(line.text)
    if cleaned and cleaned != line.text and _digits(cleaned) >= _digits(line.text):
        _replace_words(line, cleaned)
        notes.append(f"pie limpiado de basura OCR: {cleaned!r}")


def _to_image(line: Line, fallback_regions: list, notes: list[str], why: str) -> None:
    if line.bbox not in fallback_regions:
        fallback_regions.append(line.bbox)
    notes.append(f"REVISAR: {why}; región conservada como imagen")


def _single_block_layout(line: Line) -> PageLayout:
    return PageLayout(blocks=[Block(lines=[line], bbox=line.bbox)], img_w=1, img_h=1, body_font_px=0.0)
