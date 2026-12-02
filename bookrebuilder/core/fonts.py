"""Descubrimiento y resolución de fuentes tipográficas (fontconfig + escaneo de
directorios), con cadena de fuentes serif por defecto y embebido en el PDF.
"""

from __future__ import annotations

import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .config import DEFAULT_FONT_CHAIN

FONT_DIRS = (
    Path("/usr/share/fonts"),
    Path("/usr/local/share/fonts"),
    Path.home() / ".local/share/fonts",
    Path.home() / ".fonts",
)

_STYLE_KEYWORDS = {
    "bold_italic": ("bolditalic", "bold-italic", "bi.ttf", "z bold italic"),
    "bold": ("bold", "bd.ttf", "black", "semibold", "demi"),
    "italic": ("italic", "oblique", "it.ttf", "-it"),
    "regular": ("regular", "normal", "roman", "book", "-re", "re.ttf"),
}


def _normalize(name: str) -> str:
    return "".join(ch for ch in name.lower() if ch.isalnum())


def _style_of(filename: str) -> str:
    low = filename.lower()
    for style, keys in _STYLE_KEYWORDS.items():
        if any(k in low for k in keys):
            return style
    return "regular"


@dataclass
class FontSet:
    """Conjunto de archivos de una familia (regular/negrita/cursiva/negrita-cursiva)."""

    family: str
    regular: Path | None = None
    bold: Path | None = None
    italic: Path | None = None
    bold_italic: Path | None = None
    embedded: bool = True

    def file_for(self, bold: bool = False, italic: bool = False) -> Path | None:
        if bold and italic:
            return self.bold_italic or self.bold or self.regular
        if bold:
            return self.bold or self.regular
        if italic:
            return self.italic or self.regular
        return self.regular


def _fc_match(family: str, style: str) -> Path | None:
    if shutil.which("fc-match") is None:
        return None
    query = f"{family}:style={style}"
    try:
        proc = subprocess.run(["fc-match", "-f", "%{file}", query], capture_output=True, text=True, timeout=10)
        path = Path(proc.stdout.strip())
        if proc.returncode == 0 and path.is_file():
            return path
    except Exception:
        return None
    return None


def _scan_dirs(dirs: list[Path], family: str) -> FontSet:
    target = _normalize(family)
    found: dict[str, Path] = {}
    for d in dirs:
        if not d.is_dir():
            continue
        for f in d.rglob("*"):
            if f.suffix.lower() not in (".ttf", ".otf", ".ttc"):
                continue
            if target in _normalize(f.stem):
                style = _style_of(f.name)
                if style not in found or f.stat().st_size > found[style].stat().st_size:
                    found[style] = f
    if "regular" not in found and found:
        found["regular"] = next(iter(found.values()))
    return FontSet(
        family=family,
        regular=found.get("regular"),
        bold=found.get("bold"),
        italic=found.get("italic"),
        bold_italic=found.get("bold_italic"),
    )


def resolve_font_set(
    family: str | None = None,
    extra_dirs: tuple[Path, ...] = (),
    chain: list[str] = DEFAULT_FONT_CHAIN,
) -> FontSet:
    """Resuelve una familia pedida (o la primera disponible de la cadena).

    Usa ``fc-match`` si existe y, en cualquier caso, escanea los directorios
    estándar de fuentes de Linux más los adicionales indicados.
    """
    dirs = [Path(d) for d in extra_dirs if Path(d).is_dir()] + [d for d in FONT_DIRS if d.is_dir()]
    candidates = [family] if family else []
    candidates += [f for f in chain if f != family]
    for fam in candidates:
        if not fam:
            continue
        fc_files = {
            "regular": _fc_match(fam, "Regular"),
            "bold": _fc_match(fam, "Bold"),
            "italic": _fc_match(fam, "Italic"),
            "bold_italic": _fc_match(fam, "Bold Italic"),
        }
        scanned = _scan_dirs(dirs, fam)
        merged = FontSet(family=fam)
        for style in ("regular", "bold", "italic", "bold_italic"):
            merged.__dict__[style] = fc_files[style] or scanned.__dict__[style]
        if merged.regular is not None:
            return merged
        if scanned.regular is not None:
            return scanned
    return FontSet(family=family or chain[0], embedded=False)


_BASE14_FALLBACK = {
    (False, False): "tiro",
    (True, False): "tibo",
    (False, True): "tiit",
    (True, True): "tibi",
}


def base14_name(bold: bool = False, italic: bool = False) -> str:
    """Fuente base-14 de PyMuPDF (último recurso, no embebida)."""
    return _BASE14_FALLBACK[(bold, italic)]
