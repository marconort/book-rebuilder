#!/usr/bin/env python3
"""Fixture de regresión para BookRebuilder (v2, corregida).

Compara un PDF reconstruido contra la capa de texto de ocrmypdf del escaneo
original (referencia de segmentación y posiciones; los acentos de la capa no
son fiables, así que la comparación de tokens es insensible a tildes).

Uso:
    python3 verificar_salida.py original_con_ocr.pdf reconstruido.pdf

Devuelve 0 si todo pasa, 1 si alguna comprobación falla. Pensado para CI:
cada commit del pipeline debe pasar contra las mismas páginas de prueba.

Correcciones sobre la v1 de la auditoría:
  - Barras: solo se marcan como fallo las barras negras finas FUERA de la zona
    de notas al pie (y > 80 % de la página); un filete real reconstruido en
    esa zona es correcto y no debe fallar. Un filete en mitad del cuerpo es
    siempre un defecto (R10).
  - Headers: voto por mayoría SEPARADO por paridad (versos/rectos); un libro
    alterna dos plantillas y el voto global de la v1 fallaba siempre.
  - Estilos: la zona excluida es la de nota al pie (y > 80 %), no un corte fijo
    en 1050 pt que descartaba las últimas líneas del cuerpo en páginas altas.
  - Añadida comprobación de dimensiones de página.
"""

import re
import sys
import unicodedata
from collections import Counter

import pymupdf

MAX_DIF_PALABRAS = 0.15  # ±15% de palabras por página
MAX_ESTILOS_CUERPO = 20  # máx. palabras estilizadas fuera de títulos/headers/notas
MAX_BARRAS_CUERPO = 0  # cero barras negras fuera de la zona de notas
MIN_TOKENS_OK = 0.80  # 80% de tokens de la referencia presentes y en orden
MAX_BASURA_GUIAS = 0  # cero tokens basura en guías de índice (D14)
Y_HEADER = 120  # pt: por encima = header (como máximo)
FRAC_HEADER = 0.08  # ... y como máximo el 8 % superior de la página (páginas altas)
FRAC_PIE = 0.80  # y > 80% de la altura = zona de nota al pie (con su filete)


def sin_tildes(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return unicodedata.normalize("NFC", s).lower()


def y_header(page) -> float:
    """Límite de la franja de cabecera: 120 pt o el 8 % superior si es menor
    (en una página de 1133 pt, un título a 117 pt no es una cabecera)."""
    return min(Y_HEADER, FRAC_HEADER * page.rect.height)


def tokens_pagina(page, sin_basura: bool = False) -> list[str]:
    """Tokens de texto en orden de lectura, excluidos headers (y, si se pide,
    los tokens basura de guías de índice: ver basura_guias)."""
    out = []
    yh = y_header(page)
    for w in page.get_text("words"):
        if w[1] < yh:
            continue
        if sin_basura and (
            set(w[4]) <= set(".·…")
            or (_GUIA_MIXTA.match(w[4]) and not _ABREVIATURA.match(w[4]))
            or _GUIA_LETRAS.match(w[4])
        ):
            continue
        t = sin_tildes(w[4])
        t = re.sub(r"[^\wáéíóúñü]", "", t, flags=re.UNICODE)
        if t:
            out.append(t)
    return out


def estilos_cuerpo(page) -> list[str]:
    """Palabras con fuente Bold/Italic en el cuerpo (fuera de header y nota al pie)."""
    alto = page.rect.height
    res = []
    d = page.get_text("dict")
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            for s in l["spans"]:
                t = s["text"].strip()
                y = s["bbox"][1]
                if not t or y < y_header(page) or y > FRAC_PIE * alto:
                    continue
                if "Bold" in s["font"] or "Italic" in s["font"] or "Oblique" in s["font"]:
                    res.append(t)
    return res


def barras_negras_cuerpo(page) -> list:
    """Rectángulos negros finos y anchos FUERA de la zona de notas: defecto R10.

    En la zona de notas al pie (y > 80 % de la página) un filete reconstruido
    es CORRECTO y no se penaliza.
    """
    alto = page.rect.height
    res = []
    for dr in page.get_drawings():
        r = dr["rect"]
        if dr["type"] == "f" and r.height < 8 and r.width > 30 and r.y0 <= FRAC_PIE * alto:
            res.append((round(r.x0), round(r.y0), round(r.x1), round(r.y1)))
    return res


def filete_pie(page) -> int:
    """Filetes (rects negros finos) presentes en la zona de nota al pie."""
    alto = page.rect.height
    n = 0
    for dr in page.get_drawings():
        r = dr["rect"]
        if dr["type"] == "f" and r.height < 8 and r.width > 30 and r.y0 > FRAC_PIE * alto:
            n += 1
    return n


_GUIA_MIXTA = re.compile(r"^(?=(?:.*\.){3})(?=.*[^\W\d_]|.*\d).{4,}$")
_ABREVIATURA = re.compile(r"^(?:[^\W\d_]{1,3}\.){2,}[,;:)]?$")
_GUIA_LETRAS = re.compile(r"^(?=(?:.*[oO0]){3})[oOcC0mnrue]{6,}$")


def basura_guias(page) -> list[str]:
    """Tokens basura procedentes de guías de puntos de índice (D14).

    - token que mezcla al menos dos puntos con letras/cifras
      ('....0oooocooccrrren', '.....ooom...o');
    - token de 6+ letras solo del repertorio en que el OCR convierte los puntos
      ('oooooooooo', 'ommmnoo');
    - en una línea con guía (>= 3 tokens '.'), cualquier token entre el primer y
      el último punto que no sea un punto.
    Un índice bien reconstruido da cero."""
    res = []
    lines: dict[tuple, list] = {}
    for w in page.get_text("words"):
        lines.setdefault((w[5], w[6]), []).append(w[4])
    for toks in lines.values():
        for t in toks:
            if (_GUIA_MIXTA.match(t) and not _ABREVIATURA.match(t)) or _GUIA_LETRAS.match(t):
                res.append(t)
        dots = [k for k, t in enumerate(toks) if t == "."]
        if len(dots) >= 3:
            res.extend(t for t in toks[dots[0] : dots[-1] + 1] if t != "." and t not in res)
    return res


def headers(page) -> list[str]:
    out = []
    d = page.get_text("dict")
    for b in d["blocks"]:
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            if l["bbox"][1] < y_header(page):
                # los tramos ya traen su espacio (MuPDF lo pone al inicio del
                # siguiente): unirlos con " " fabricaba dobles espacios ('del  shock')
                out.append("".join(s["text"] for s in l["spans"]).strip())
    return out


def subsecuencia_en_orden(ref: list[str], sal: list[str]) -> float:
    """Similitud de secuencia de tokens (0-1) entre referencia y salida."""
    import difflib

    sm = difflib.SequenceMatcher(a=ref, b=sal, autojunk=False)
    return sm.ratio()


def plantilla_header(h: str) -> str:
    return sin_tildes(re.sub(r"\d+", "N", h))


def letras_header(h: str) -> str:
    """Letras de una cabecera, sin tildes, espacios ni cifras (clave de sección)."""
    return re.sub(r"[^a-zñ]", "", sin_tildes(h))


def similitud(a: str, b: str) -> float:
    import difflib

    return difflib.SequenceMatcher(a=a, b=b, autojunk=False).ratio()


def main(origen: str, salida: str) -> int:
    ref = pymupdf.open(origen)
    rec = pymupdf.open(salida)
    if ref.page_count != rec.page_count:
        print(f"FATAL: {ref.page_count} páginas en el original vs {rec.page_count} en la salida")
        return 1

    fallos = 0
    print(
        f"{'pág':>4} {'palabras ref/sal':>16} {'tokens ok':>9} {'estilos':>8} {'barras':>7} {'pie':>4} "
        f"{'basura':>6}  headers"
    )
    for i in range(ref.page_count):
        pr, ps = ref[i], rec[i]
        if abs(pr.rect.width - ps.rect.width) > 0.5 or abs(pr.rect.height - ps.rect.height) > 0.5:
            print(f"FATAL: página {i + 1} cambia de tamaño ({pr.rect} -> {ps.rect})")
            return 1
        # la referencia (capa ocrmypdf) trae la basura de las guías de índice
        # como "palabras": no cuenta como texto que la salida deba reproducir
        tr, ts = tokens_pagina(pr, sin_basura=True), tokens_pagina(ps)
        dif = abs(len(ts) - len(tr)) / max(1, len(tr))
        ok_tokens = subsecuencia_en_orden(tr, ts)
        est = estilos_cuerpo(ps)
        barras = barras_negras_cuerpo(ps)
        pie = filete_pie(ps)
        hdrs = headers(ps)
        basura = basura_guias(ps)

        problemas = []
        if dif > MAX_DIF_PALABRAS:
            problemas.append(f"palabras ±{dif * 100:.0f}%")
        if ok_tokens < MIN_TOKENS_OK:
            problemas.append(f"tokens {ok_tokens * 100:.0f}%")
        if len(est) > MAX_ESTILOS_CUERPO:
            problemas.append(f"estilos {len(est)}")
        if len(barras) > MAX_BARRAS_CUERPO:
            problemas.append(f"barras {len(barras)} en {barras}")
        if len(basura) > MAX_BASURA_GUIAS:
            problemas.append(f"basura en guías {len(basura)}: {basura[:5]}")
        fallos += len(problemas)
        print(
            f"{i + 1:>4} {len(tr):>7}/{len(ts):<7} {ok_tokens * 100:>8.0f}% {len(est):>8} {len(barras):>7} {pie:>4} "
            f"{len(basura):>6}  " + " | ".join(hdrs) + ("   FALLO: " + ", ".join(problemas) if problemas else "")
        )

    # consistencia de headers por SECCIÓN: un libro tiene varias plantillas
    # ("N La doctrina del shock", "Agradecimientos N", "Sumario N") y un extracto
    # puede no ser contiguo, así que no se vota por paridad de índice. Es fallo
    # una cabecera CASI igual a una plantilla mayoritaria pero distinta (lectura
    # rota: 'sboct', 'Ladoctrina'); una sección distinta no lo es.
    todos = [h for i in range(rec.page_count) for h in headers(rec[i])]
    claves = [letras_header(h) for h in todos]
    cuenta = Counter(k for k in claves if k)
    for h, k in zip(todos, claves):
        if not k or cuenta[k] >= 2:
            continue
        casi = [m for m, n in cuenta.items() if n >= 2 and similitud(k, m) >= 0.75]
        if casi:
            print(f"FALLO: header {h!r} es una lectura rota de la plantilla '{casi[0]}'")
            fallos += 1

    print(f"\n{'OK: sin fallos' if fallos == 0 else f'FALLOS: {fallos}'}")
    return 0 if fallos == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) != 2 + 1:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1], sys.argv[2]))
