"""Selección automática de fuente y tamaño por métrica (AGENTS.md §3).

Idea: las cajas OCR (Tesseract) son cajas de TINTA. Para cada palabra, con las
métricas de tinta reales de una fuente candidata (altura de tinta y anchura de
tinta del texto, en em) se obtienen dos tamaños implícitos:

- ``fs_h = alto_px / alto_em``  (tamaño que explica la altura de la palabra)
- ``fs_w = ancho_px / ancho_em`` (tamaño que explica su anchura)

Con la fuente correcta ambos coinciden en TODAS las palabras (salvo ruido de
±1 px). Una fuente más ancha/estrecha desplaza la mediana de ``log(fs_w/fs_h)``
y una fuente con proporciones de glifo distintas la dispersa. La puntuación es
``|mediana(r)| + 1,4826·MAD(r)`` con ``r = log(fs_w/fs_h)`` (menor = mejor).

Además, la mediana de ``fs_h`` con la fuente elegida es una medida directa del
tamaño de cuerpo (independiente de heurísticas de altura de caja), que se usa
para corregir el sesgo del estimador de ``layout`` (un único escalar por página,
sin ruido línea a línea).

Las métricas de tinta se miden RASTERIZANDO cada glifo con PyMuPDF (su
``Font.glyph_bbox`` devuelve la caja de la fuente entera, no la del glifo), con
caché por archivo de fuente. Nunca se deforman glifos: solo se elige familia y
tamaño uniforme.

Reglas conservadoras: solo se cambia de la fuente por defecto de la cadena si la
mejor candidata la mejora claramente (``SWITCH_RATIO``) con suficientes palabras
medibles; una candidata sin todos los glifos del texto se descarta; las capas OCR
reutilizadas (``pdf-layer``) no tienen cajas de tinta: sus palabras se re-miden
sobre la imagen (``samples_from_lines(..., ink=...)``).
"""

from __future__ import annotations

import math
import shutil
import subprocess
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pymupdf

from .config import DEFAULT_FONT_CHAIN
from .fonts import FontSet, _normalize, base14_name, resolve_font_set

EXTRA_SERIF_CANDIDATES = [
    "TeX Gyre Termes",
    "TeX Gyre Pagella",
    "TeX Gyre Schola",
    "TeX Gyre Bonum",
    "Libertinus Serif",
    "Linux Libertine O",
    "Crimson Pro",
    "Crimson Text",
    "Libre Baskerville",
    "Libre Caslon Text",
    "Source Serif 4",
    "Source Serif Pro",
    "PT Serif",
    "Gelasio",
    "Cardo",
    "Charis SIL",
    "Gentium Plus",
    "Gentium Book Plus",
    "Bitstream Charter",
    "Caladea",
    "Merriweather",
    "Lora",
    "Spectral",
    "Alegreya",
    "FreeSerif",
]

MIN_WORDS_DOCUMENT = 40
MIN_WORDS_PAGE = 60
MIN_WORDS_SIZE = 12
MIN_WORDS_TITLE = 12
SWITCH_RATIO = 0.85
PAGE_SWITCH_RATIO = 0.75
TITLE_SWITCH_RATIO = 0.80
MIN_COVERAGE = 0.999
MISSING_STYLE_PENALTY = 0.02
MIN_WORD_CONF = 80.0
MIN_WORD_H_PX = 8

_EMBEDDABLE = (".ttf", ".otf", ".ttc")
_RENDER_FS = 60.0
_CELL = 130.0
_COLS = 16
_ZOOM = 2.0


@dataclass(frozen=True)
class WordSample:
    """Palabra medible: texto y tamaño de su caja de tinta en píxeles de OCR."""

    text: str
    w_px: float
    h_px: float


@dataclass
class GlyphInk:
    """Tinta de un glifo en em: ``top``/``bottom`` respecto a la línea base
    (positivo hacia arriba), ``lsb``/``rsb`` márgenes de tinta respecto a la
    caja de avance, ``adv`` avance."""

    top: float
    bottom: float
    lsb: float
    rsb: float
    adv: float


class InkMetrics:
    """Métricas de tinta por carácter de un archivo de fuente (o base-14 si
    ``path`` es None), medidas rasterizando y cacheadas de forma perezosa."""

    def __init__(self, path: str | None):
        self.path = path
        self.font = pymupdf.Font(fontfile=path) if path else pymupdf.Font(fontname=base14_name())
        self.ink: dict[str, GlyphInk | None] = {}

    def has_glyph(self, ch: str) -> bool:
        return bool(self.font.has_glyph(ord(ch)))

    def ensure(self, chars: set[str]) -> None:
        """Mide los caracteres que aún no estén en caché (en un único render)."""
        todo = sorted(c for c in chars if c not in self.ink and not c.isspace())
        if not todo:
            return
        for c in todo:
            if not self.has_glyph(c):
                self.ink[c] = None
        todo = [c for c in todo if c not in self.ink]
        if not todo:
            return
        rows = math.ceil(len(todo) / _COLS)
        doc = pymupdf.open()
        page = doc.new_page(width=_COLS * _CELL, height=rows * _CELL)
        origins: list[tuple[float, float]] = []
        for k, c in enumerate(todo):
            x = (k % _COLS) * _CELL + 0.35 * _CELL
            y = (k // _COLS) * _CELL + 0.75 * _CELL
            origins.append((x, y))
            if self.path:
                page.insert_text((x, y), c, fontname="F0", fontfile=self.path, fontsize=_RENDER_FS)
            else:
                page.insert_text((x, y), c, fontname=base14_name(), fontsize=_RENDER_FS)
        pix = page.get_pixmap(matrix=pymupdf.Matrix(_ZOOM, _ZOOM), colorspace=pymupdf.csGRAY)
        arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
        doc.close()
        for k, c in enumerate(todo):
            col, row = k % _COLS, k // _COLS
            x0, y0 = int(col * _CELL * _ZOOM), int(row * _CELL * _ZOOM)
            cell = arr[y0 : y0 + int(_CELL * _ZOOM), x0 : x0 + int(_CELL * _ZOOM)]
            ys, xs = np.nonzero(cell < 128)
            if ys.size == 0:
                self.ink[c] = None
                continue
            ox, oy = origins[k]
            adv = float(self.font.glyph_advance(ord(c)))
            top = (oy - (y0 + ys.min()) / _ZOOM) / _RENDER_FS
            bottom = (oy - (y0 + ys.max() + 1) / _ZOOM) / _RENDER_FS
            left = ((x0 + xs.min()) / _ZOOM - ox) / _RENDER_FS
            right = ((x0 + xs.max() + 1) / _ZOOM - ox) / _RENDER_FS
            self.ink[c] = GlyphInk(top=top, bottom=bottom, lsb=left, rsb=adv - right, adv=adv)

    def word_em(self, text: str) -> tuple[float, float] | None:
        """(alto_em, ancho_em) de la tinta de ``text``; None si falta algún glifo."""
        inks = [self.ink.get(c) for c in text]
        if not inks or any(g is None for g in inks):
            return None
        top = max(g.top for g in inks)
        bottom = min(g.bottom for g in inks)
        width = sum(g.adv for g in inks) - inks[0].lsb - inks[-1].rsb
        h = top - bottom
        if h <= 0.05 or width <= 0.05:
            return None
        return h, width


@lru_cache(maxsize=64)
def _ink_metrics(path: str | None) -> InkMetrics:
    return InkMetrics(path)


def ink_metrics_for(fontset: FontSet) -> InkMetrics:
    """Métricas de tinta de la variante regular de ``fontset`` (cacheadas)."""
    regular = fontset.file_for()
    return _ink_metrics(str(regular) if regular else None)


def qualifies(text: str, conf: float, h_px: float, bold: bool = False, italic: bool = False) -> bool:
    """Palabra útil para medir: >= 3 caracteres, mayoritariamente letras,
    confianza alta, altura suficiente y en redonda (las negritas/cursivas usan
    otros archivos de la familia)."""
    t = text.strip()
    if len(t) < 3 or bold or italic or conf < MIN_WORD_CONF or h_px < MIN_WORD_H_PX:
        return False
    return sum(ch.isalpha() for ch in t) >= 2 * len(t) / 3


def ink_mask(gray: np.ndarray) -> np.ndarray:
    """Máscara de tinta (Otsu) de una imagen de página de cualquier polaridad."""
    flag = cv2.THRESH_BINARY if int(np.median(gray)) < 128 else cv2.THRESH_BINARY_INV
    return cv2.threshold(gray, 0, 255, flag | cv2.THRESH_OTSU)[1]


def _ink_box(ink: np.ndarray, w) -> tuple[float, float] | None:
    """(ancho, alto) de la tinta dentro de la caja de la palabra ``w``."""
    h, wd = ink.shape
    x0, y0, x1, y1 = max(0, int(w.x0)), max(0, int(w.y0)), min(wd, int(w.x1)), min(h, int(w.y1))
    crop = ink[y0:y1, x0:x1]
    if crop.size == 0:
        return None
    ys, xs = np.nonzero(crop)
    if ys.size == 0:
        return None
    return float(xs.max() - xs.min() + 1), float(ys.max() - ys.min() + 1)


def samples_from_lines(lines, kinds=("body",), ink: np.ndarray | None = None) -> list[WordSample]:
    """Extrae palabras medibles de líneas de layout de los tipos indicados.

    Con ``ink`` (máscara de tinta de la página) las cajas se re-miden sobre la
    imagen: imprescindible con una capa OCR reutilizada (pdf-layer), cuyas cajas
    tienen la altura uniforme de la fuente invisible y no la de la tinta (R4b:
    'solo 0/2 palabras medibles' con ~1.600 palabras de cuerpo)."""
    out: list[WordSample] = []
    for ln in lines:
        if ln.kind not in kinds:
            continue
        for w in ln.words:
            if getattr(w, "low_conf", False):
                continue
            if ink is not None:
                box = _ink_box(ink, w)
                if box is None:
                    continue
                ww, hh = box
            else:
                ww, hh = float(w.w), float(w.h)
            if qualifies(w.text, w.conf, hh, w.bold, w.italic):
                out.append(WordSample(w.text.strip(), ww, hh))
    return out


def _ratios(metrics: InkMetrics, words: list[WordSample]) -> tuple[np.ndarray, np.ndarray]:
    """(log fs_w - log fs_h, log fs_h) por palabra medible con esta fuente."""
    metrics.ensure({c for w in words for c in w.text})
    r: list[float] = []
    lh: list[float] = []
    for w in words:
        em = metrics.word_em(w.text)
        if em is None:
            continue
        h_em, w_em = em
        log_h = math.log(w.h_px / h_em)
        r.append(math.log(w.w_px / w_em) - log_h)
        lh.append(log_h)
    return np.asarray(r), np.asarray(lh)


def coverage(metrics: InkMetrics, texts: list[str]) -> float:
    """Fracción de apariciones de caracteres (sin espacios) con glifo en la fuente."""
    total = 0
    ok = 0
    for t in texts:
        for ch in t:
            if ch.isspace():
                continue
            total += 1
            ok += metrics.has_glyph(ch)
    return ok / total if total else 1.0


def score_font(metrics: InkMetrics, words: list[WordSample]) -> tuple[float, int]:
    """Puntuación de parecido (menor = mejor) y nº de palabras medidas."""
    r, _ = _ratios(metrics, words)
    if r.size == 0:
        return float("inf"), 0
    med = float(np.median(r))
    mad = float(np.median(np.abs(r - med)))
    return abs(med) + 1.4826 * mad, int(r.size)


def estimate_size_px(metrics: InkMetrics, words: list[WordSample]) -> float | None:
    """Tamaño de fuente (px de OCR) que explica la altura de tinta de las palabras
    con esta fuente: mediana geométrica de ``fs_h``. None si hay pocas palabras."""
    _, lh = _ratios(metrics, words)
    if lh.size < MIN_WORDS_SIZE:
        return None
    return float(math.exp(float(np.median(lh))))


@lru_cache(maxsize=1)
def _installed_families() -> frozenset[str] | None:
    """Familias instaladas según ``fc-list`` (normalizadas); None si no hay fontconfig."""
    if shutil.which("fc-list") is None:
        return None
    try:
        proc = subprocess.run(["fc-list", ":", "family"], capture_output=True, text=True, timeout=20)
    except Exception:
        return None
    fams: set[str] = set()
    for line in proc.stdout.splitlines():
        for fam in line.split(","):
            if fam.strip():
                fams.add(_normalize(fam))
    return frozenset(fams)


@dataclass
class Candidate:
    """Familia candidata resuelta con sus métricas."""

    family: str
    fontset: FontSet
    metrics: InkMetrics
    score: float = float("inf")
    n_words: int = 0
    penalty: float = 0.0

    @property
    def total(self) -> float:
        return self.score + self.penalty


@dataclass
class FontChoice:
    """Resultado de la selección (para el informe)."""

    fontset: FontSet
    headings: FontSet | None
    notes: list[str] = field(default_factory=list)


class FontSelector:
    """Selección de familia por métrica, compartida por todo el trabajo.

    ``fixed_family`` (``--font``) desactiva la elección de familia de cuerpo
    (el usuario manda), pero el tamaño se sigue midiendo con su métrica.
    """

    def __init__(
        self,
        fixed_family: str | None = None,
        fixed_headings: str | None = None,
        mode: str = "document",
        extra_candidates: tuple[str, ...] = (),
        extra_dirs: tuple[Path, ...] = (),
    ):
        self.mode = mode
        self.extra_dirs = extra_dirs
        self.fixed_family = fixed_family
        self.fixed_headings = fixed_headings
        self.default = resolve_font_set(fixed_family, extra_dirs)
        self.headings = resolve_font_set(fixed_headings, extra_dirs) if fixed_headings else None
        self.current = self.default
        self.notes: list[str] = []
        self._extra = tuple(extra_candidates)
        self._candidates: list[Candidate] | None = None
        self._doc_score: float | None = None
        self.chosen = False
        self.fixed_missing = bool(fixed_family) and _normalize(self.default.family) != _normalize(fixed_family)
        if self.fixed_missing:
            self.notes.append(
                f"REVISAR: la fuente pedida {fixed_family!r} no está instalada; se elige la sustituta por métrica"
            )
        if (
            fixed_headings
            and self.headings is not None
            and _normalize(self.headings.family) != _normalize(fixed_headings)
        ):
            self.notes.append(
                f"REVISAR: la fuente de títulos pedida {fixed_headings!r} no está instalada; "
                f"se usa {self.headings.family!r}"
            )
        if self.default.regular is None:
            self.notes.append("REVISAR: ninguna fuente de la cadena instalada; se usa Times base-14 (no embebida)")

    @property
    def auto_body(self) -> bool:
        return self.mode != "off" and (not self.fixed_family or self.fixed_missing)

    @property
    def auto_headings(self) -> bool:
        return self.mode != "off" and not self.fixed_headings

    def candidates(self) -> list[Candidate]:
        """Familias candidatas INSTALADAS (cadena por defecto primero)."""
        if self._candidates is not None:
            return self._candidates
        installed = _installed_families()
        seen: set[str] = set()
        out: list[Candidate] = []
        for fam in [*self._extra, *DEFAULT_FONT_CHAIN, *EXTRA_SERIF_CANDIDATES]:
            key = _normalize(fam)
            if key in seen:
                continue
            seen.add(key)
            if installed is not None and key not in installed and not self.extra_dirs:
                continue
            fs = resolve_font_set(fam, self.extra_dirs, chain=[])
            if fs.regular is None or _normalize(fs.family) != key:
                continue
            if fs.regular.suffix.lower() not in _EMBEDDABLE:
                continue
            penalty = (MISSING_STYLE_PENALTY if fs.italic is None else 0.0) + (
                MISSING_STYLE_PENALTY if fs.bold is None else 0.0
            )
            out.append(Candidate(family=fam, fontset=fs, metrics=ink_metrics_for(fs), penalty=penalty))
        self._candidates = out
        return out

    def _rank(self, words: list[WordSample], texts: list[str]) -> list[Candidate]:
        ranked: list[Candidate] = []
        for cand in self.candidates():
            if coverage(cand.metrics, texts) < MIN_COVERAGE:
                continue
            cand.score, cand.n_words = score_font(cand.metrics, words)
            if cand.n_words > 0:
                ranked.append(cand)
        ranked.sort(key=lambda c: c.total)
        return ranked

    def _default_total(self, words: list[WordSample]) -> float:
        metrics = ink_metrics_for(self.default)
        score, n = score_font(metrics, words)
        if n == 0:
            return float("inf")
        penalty = (MISSING_STYLE_PENALTY if self.default.italic is None else 0.0) + (
            MISSING_STYLE_PENALTY if self.default.bold is None else 0.0
        )
        return score + penalty

    def choose_document(
        self,
        body: list[WordSample],
        titles: list[WordSample],
        texts: list[str],
        source: str = "muestra del documento",
    ) -> None:
        """Elige la familia de cuerpo (y de títulos) a partir de palabras medibles.

        Solo se cambia de la fuente por defecto si la mejor candidata la mejora
        en al menos ``1 - SWITCH_RATIO`` y hay ``MIN_WORDS_DOCUMENT`` palabras."""
        if self.chosen:
            return
        self.chosen = True
        if self.auto_body:
            if len(body) < MIN_WORDS_DOCUMENT:
                self.notes.append(
                    f"fuente de cuerpo: {self.default.family} (cadena por defecto; solo {len(body)} palabras "
                    f"medibles en la {source}, mínimo {MIN_WORDS_DOCUMENT})"
                )
            else:
                ranked = self._rank(body, texts)
                base = self._default_total(body)
                self._doc_score = base
                if (
                    ranked
                    and ranked[0].total <= SWITCH_RATIO * base
                    and ranked[0].fontset.regular != self.default.regular
                ):
                    best = ranked[0]
                    self.current = best.fontset
                    self._doc_score = best.total
                    self.notes.append(
                        f"fuente de cuerpo: {best.fontset.family} (elegida por métrica sobre {best.n_words} palabras: "
                        f"puntuación {best.total:.3f} frente a {base:.3f} de {self.default.family})"
                    )
                else:
                    alt = ", ".join(f"{c.fontset.family} {c.total:.3f}" for c in ranked[:3])
                    self.notes.append(
                        f"fuente de cuerpo: {self.default.family} (puntuación {base:.3f} sobre {len(body)} palabras; "
                        f"ninguna candidata la mejora un {100 * (1 - SWITCH_RATIO):.0f} %; mejores: {alt or '—'})"
                    )
        else:
            self.notes.append(f"fuente de cuerpo: {self.default.family} (fijada por el usuario)")
        if self.auto_headings and len(titles) >= MIN_WORDS_TITLE:
            ranked = self._rank(titles, texts)
            body_metrics = ink_metrics_for(self.current)
            body_score, n = score_font(body_metrics, titles)
            if (
                ranked
                and n > 0
                and ranked[0].fontset.regular != self.current.regular
                and ranked[0].total <= TITLE_SWITCH_RATIO * body_score
            ):
                self.headings = ranked[0].fontset
                self.notes.append(
                    f"fuente de títulos: {self.headings.family} (elegida por métrica sobre {ranked[0].n_words} "
                    f"palabras de título: {ranked[0].total:.3f} frente a {body_score:.3f} de {self.current.family})"
                )

    def page_fontset(self, words: list[WordSample], texts: list[str]) -> tuple[FontSet, str | None]:
        """Modo ``page``: familia para una página concreta. Se conserva la del
        documento salvo que otra la mejore claramente (``PAGE_SWITCH_RATIO``)
        con ``MIN_WORDS_PAGE`` palabras; devuelve (fontset, nota o None)."""
        if self.mode != "page" or not self.auto_body or len(words) < MIN_WORDS_PAGE:
            return self.current, None
        ranked = self._rank(words, texts)
        cur_score, n = score_font(ink_metrics_for(self.current), words)
        if not ranked or n == 0:
            return self.current, None
        best = ranked[0]
        if best.fontset.regular != self.current.regular and best.total <= PAGE_SWITCH_RATIO * cur_score:
            return best.fontset, (
                f"fuente de página: {best.fontset.family} ({best.total:.3f} frente a {cur_score:.3f} "
                f"de {self.current.family})"
            )
        return self.current, None
