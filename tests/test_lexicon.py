"""R11 — árbitro léxico y R11b — recompresión de fallback.

- El diccionario acepta palabras REALES de baja confianza ("humana", dígitos);
  nunca acepta palabras inexistentes ni toca nombres propios (no se inventa).
- Todo fallback de página re-codifica PNG/bytes grandes a JPEG de trabajo:
  la portada del Klein entraba como PNG de 1 MB (medido).
"""

from __future__ import annotations

import numpy as np
import pytest

from bookrebuilder.core.model import Line, PageLayout, RawWord

pytestmark = pytest.mark.skipif(
    __import__("importlib.util", fromlist=["find_spec"]).find_spec("spellchecker") is None,
    reason="pyspellchecker no está instalado (extra 'lexicon')",
)

from bookrebuilder.core import lexicon  # noqa: E402
from bookrebuilder.core.pipeline import _lexical_recover  # noqa: E402


def test_recover_word_accepts_real_words_and_digits():
    assert lexicon.recover_word("humana", 50.0, "spa")
    assert lexicon.recover_word("Estados", 50.0, "spa")
    assert lexicon.recover_word("15", 45.0, "spa")  # número de página del índice
    assert lexicon.recover_word("3.", 50.0, "spa")  # numeral de entrada (dígito+punto)


def test_recover_word_never_invents():
    assert not lexicon.recover_word("zzzqq", 60.0, "spa")
    assert not lexicon.recover_word("aparevest", 80.0, "spa")  # no existe: no se corrige
    assert not lexicon.recover_word("Flaherty", 60.0, "spa")  # nombre propio: protegido
    assert not lexicon.recover_word("humana", 30.0, "spa")  # confianza desastrosa: no


def test_lexical_recover_clears_only_real_words():
    words = [
        RawWord(text="humana", x0=10, y0=10, x1=60, y1=24, conf=50.0, low_conf=True),
        RawWord(text="zzzqq", x0=70, y0=10, x1=120, y1=24, conf=50.0, low_conf=True),
        RawWord(text="15", x0=130, y0=10, x1=150, y1=24, conf=48.0, low_conf=True),
    ]
    line = Line(words=words, bbox=(10.0, 10.0, 150.0, 24.0), baseline_px=22.0, kind="body")
    from types import SimpleNamespace

    layout = PageLayout(blocks=[SimpleNamespace(lines=[line])], rules=[], body_font_px=10.0, img_w=200, img_h=50)
    accepted = _lexical_recover(layout, "spa")
    assert accepted == 2  # humana y 15; zzzqq queda como estaba
    flags = [w.low_conf for w in layout.blocks[0].lines[0].words]
    assert flags == [False, True, False]


def test_fallback_image_reencodes_big_png():
    import cv2
    import pymupdf

    from bookrebuilder.core.rebuild import insert_fallback_image
    from bookrebuilder.core.renderer import PageImage

    rng = np.random.default_rng(3)
    big = rng.integers(0, 90, (900, 600, 3), dtype=np.uint8)  # ruido: PNG enorme
    ok, buf = cv2.imencode(".png", big)
    assert ok
    png = buf.tobytes()
    assert len(png) > 200_000
    img = PageImage(img=big, sx=1.0, sy=1.0, dpi=150.0, raw_bytes=png)
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=900)
    insert_fallback_image(page, img, 85)
    im = page.get_images(full=True)[0]
    info = doc.extract_image(im[0])
    assert info["ext"] == "jpeg", "el PNG grande debe re-codificarse a JPEG"
    assert len(info["image"]) < len(png)


def test_fallback_image_keeps_native_jpeg():
    import cv2
    import pymupdf

    from bookrebuilder.core.rebuild import insert_fallback_image
    from bookrebuilder.core.renderer import PageImage

    gray = np.full((400, 300, 3), 250, np.uint8)
    cv2.putText(gray, "texto", (30, 200), cv2.FONT_HERSHEY_SIMPLEX, 1.5, 20, 3)
    ok, buf = cv2.imencode(".jpg", gray, [cv2.IMWRITE_JPEG_QUALITY, 85])
    jpg = buf.tobytes()
    img = PageImage(img=gray, sx=1.0, sy=1.0, dpi=150.0, raw_bytes=jpg)
    doc = pymupdf.open()
    page = doc.new_page(width=300, height=400)
    insert_fallback_image(page, img, 60)
    im = page.get_images(full=True)[0]
    info = doc.extract_image(im[0])
    assert info["image"] == jpg, "el JPEG nativo pequeño se incrusta tal cual (fidelidad)"
