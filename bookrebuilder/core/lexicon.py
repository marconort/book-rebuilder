"""Árbitro léxico (R11): el diccionario decide sobre las palabras dudosas.

Medido en el Klein a 86 dpi (tesseract): palabras reales como "humana" o
"Estados", los numerales de las entradas (1, 2, 3…) y los números de página
caían a recorte de imagen por confianza baja, y confusiones e↔c sobrevivían
como texto porque la confianza las daba por buenas. Ni la confianza ni la
geometría saben si una palabra existe: este módulo añade esa pieza.

Regla conservadora vinculante: SOLO se aceptan palabras que EXISTEN en el
diccionario (o dígitos). Nunca se "corrige" inventando un candidato: un nombre
propio fuera de diccionario es válido y debe conservarse como está (o como
imagen si el OCR duda mucho), no sustituido por otra palabra parecida.

Dependencia opcional, Python puro, local, sin servicios externos:
``pip install pyspellchecker`` (extra 'lexicon'). Sin ella, el módulo no
opera (todo sigue como antes).
"""

from __future__ import annotations

import importlib.util
import re

_MIN_ACCEPT_CONF = 45.0  # por debajo, ni el diccionario salva una palabra
_MIN_ACCEPT_CONF_DIGIT = 25.0  # numerales: el texto es un patrón numérico puro, el riesgo de falsos es mínimo

_DIGIT_LIKE = re.compile(r"[0-9]{1,3}\.?")

_WORD_RE = re.compile(r"[a-záéíóúüñàèìòùâêîôûç]", re.IGNORECASE)
_PUNCT = ".,;:«»\"'()[]¿?¡!·—–|-"
_LANGS = {"spa": "es", "fra": "fr", "eng": "en", "deu": "de", "ita": "it", "por": "pt", "cat": "ca"}

_checkers: dict[str, object] = {}


def available() -> bool:
    return importlib.util.find_spec("spellchecker") is not None


def _checker(lang: str):
    if lang not in _checkers:
        from spellchecker import SpellChecker

        _checkers[lang] = SpellChecker(language=lang)
    return _checkers[lang]


def _lang_of(language: str) -> str:
    return _LANGS.get((language or "")[:3].lower(), "es")


def is_word(word: str, language: str = "spa") -> bool:
    """¿La palabra existe? Dígitos y siglas con puntos cuentan; la puntuación
    envolvente no; sin letras no se arbitra (False: al criterio de confianza)."""
    t = word.strip().strip(_PUNCT)
    if not t:
        return False
    if t.isdigit():
        return True
    if re.fullmatch(r"[A-ZÁÉÍÓÚÑÜ]{1,4}\.", t):  # siglas abreviadas (N. de la T)
        return True
    if not _WORD_RE.search(t):
        return False
    try:
        checker = _checker(_lang_of(language))
    except Exception:
        return False
    low = t.lower()
    return low in checker


def recover_word(word: str, conf: float, language: str = "spa") -> bool:
    """Decisión por palabra dudosa: True si debe aceptarse como texto.

    Se acepta si existe en el diccionario (o es dígito) y la confianza no es
    desastrosa (>= 45). Nunca True para inventar: si no existe, False y la
    palabra sigue el camino conservador de siempre (texto marcado o recorte).
    """
    if not available():
        return False
    t = word.strip().strip(_PUNCT)
    floor = _MIN_ACCEPT_CONF_DIGIT if _DIGIT_LIKE.fullmatch(t) else _MIN_ACCEPT_CONF
    if conf < floor:
        return False
    return is_word(word, language)
