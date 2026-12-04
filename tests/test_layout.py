"""Tests del agrupado geométrico de palabras en líneas y bloques."""

from __future__ import annotations

import numpy as np

from bookrebuilder.core.layout import build_layout, group_lines
from bookrebuilder.core.model import Line, OcrPage, RawWord


def _word(text, x0, y0, x1, y1, conf=95.0):
    return RawWord(text=text, x0=x0, y0=y0, x1=x1, y1=y1, conf=conf)


def test_group_lines_two_columns():
    words = []
    for y in (100, 140, 180):
        words += [_word("izq", 100, y, 160, y + 30), _word("col", 140, y, 200, y + 30)]
        words += [_word("der", 400, y, 460, y + 30), _word("col", 440, y, 500, y + 30)]
    lines = group_lines(words)
    assert len(lines) == 6
    for ln in lines:
        assert len(ln.words) == 2
    assert all(ln.font_px > 0 for ln in lines)
    assert all(ln.bbox[1] < ln.baseline_px <= ln.bbox[3] for ln in lines)


def test_build_layout_blocks_and_order():
    words = []
    for y in (100, 140, 180):
        words += [_word("a", 100, y, 150, y + 28), _word("b", 160, y, 210, y + 28)]
        words += [_word("c", 400, y, 450, y + 28), _word("d", 460, y, 510, y + 28)]
    title = [_word("TITULO", 200, 40, 390, 78)]
    ocr = OcrPage(words=words + title, img_w=600, img_h=800, engine="test")
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    assert len(layout.blocks) == 3
    assert layout.blocks[0].lines[0].kind == "title"
    body_kinds = [ln.kind for b in layout.blocks[1:] for ln in b.lines]
    assert set(body_kinds) == {"body"}
    assert layout.body_font_px > 0


def test_low_conf_words_kept_but_flagged():
    words = [_word("bien", 100, 100, 150, 128, conf=90), _word("mal", 160, 100, 200, 128, conf=10)]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    all_words = [w for b in layout.blocks for ln in b.lines for w in ln.words]
    assert [w.text for w in all_words] == ["bien", "mal"]
    by_text = {w.text: w for w in all_words}
    assert by_text["mal"].low_conf is True and by_text["bien"].low_conf is False


def test_page_number_classification():
    words = [_word("42", 280, 760, 310, 790, conf=99)]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    assert layout.blocks[0].lines[0].kind in ("page_number", "footer")


def test_rule_detection():
    words = [
        _word("texto normal", 100, 100, 250, 128),
        _word("----", 100, 200, 400, 206),
        _word("nota", 100, 220, 160, 240),
    ]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    assert any(r.kind == "rule" for r in layout.rules)
    assert all(ln.kind != "rule" for b in layout.blocks for ln in b.lines)


def test_italic_slant_detection():
    import numpy as np

    h, w = 800, 600
    binary = np.zeros((h, w), np.uint8)
    for y in range(100, 170):
        x = 200 - int((y - 100) * 0.6)
        binary[y, x : x + 6] = 255
    for y in range(300, 370):
        binary[y, 100:106] = 255
    words = [
        _word("cursiva", 120, 95, 210, 175),
        _word("normal", 90, 295, 200, 375),
    ]
    ocr = OcrPage(words=words, img_w=w, img_h=h)
    layout = build_layout(ocr, binary=binary, min_conf=40.0)
    italic_flags = {ln.text: ln.italic for b in layout.blocks for ln in b.lines}
    assert italic_flags.get("cursiva") is True
    assert italic_flags.get("normal") is False


def test_ensure_min_dpi_upscales():
    import numpy as np

    from bookrebuilder.core.renderer import PageImage, ensure_min_dpi

    img = PageImage(img=np.zeros((100, 80, 3), np.uint8), sx=1.0, sy=1.0, dpi=87.0)
    big = ensure_min_dpi(img, min_dpi=300.0)
    assert big.dpi == 300.0
    assert big.w > 80 and big.h > 100
    assert abs(big.sx - 1.0 * 87 / 300) < 1e-9
    same = ensure_min_dpi(PageImage(img=np.zeros((10, 10, 3), np.uint8), sx=1, sy=1, dpi=300), 300.0)
    assert same.dpi == 300.0 and same.w == 10


def test_italic_no_false_positives_on_noisy_short_line():
    import numpy as np

    h, w = 800, 600
    binary = np.zeros((h, w), np.uint8)
    for y in range(100, 170):
        x = 200 - int((y - 100) * 0.6)
        binary[y, x : x + 6] = 255
    for y in range(300, 370):
        binary[y, 100:106] = 255
    for y in (500, 503, 506):
        binary[y, 200:230] = 255
    words = [
        _word("cursiva", 120, 95, 210, 175),
        _word("normal", 90, 295, 200, 375),
        _word("corta", 195, 495, 235, 510),
    ]
    ocr = OcrPage(words=words, img_w=w, img_h=h)
    layout = build_layout(ocr, binary=binary, min_conf=40.0)
    flags = {ln.text: ln.italic for b in layout.blocks for ln in b.lines}
    assert flags["cursiva"] is True
    assert flags["normal"] is False
    assert flags["corta"] is False


def test_footnote_block_reads_after_body():
    words = []
    for i in range(10):
        words.append(_word(f"linea cuerpo {i} texto normal del parrafo", 100, 100 + i * 30, 400, 128 + i * 30))
    words.append(_word("1 nota al pie pequena", 100, 700, 320, 720, conf=90))
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    texts = [" ".join(ln.text for ln in b.lines) for b in layout.blocks]
    assert any("linea cuerpo" in t for t in texts)
    assert texts[-1].strip().startswith("1 nota"), f"la nota debe ir al final: {texts}"


def test_detect_rules_rejects_fragment_sharing_row_with_text():
    """Un fragmento de tinta que comparte sus filas con una línea de texto
    (serifs, R10) se rechaza por AISLAMIENTO DE FILA aunque solape el bbox de
    la línea y aunque el OCR no haya reclamado la línea."""
    import cv2
    import numpy as np

    from bookrebuilder.core.layout import Line, detect_rules

    binary = np.zeros((1400, 1000), np.uint8)
    cv2.rectangle(binary, (600, 1200), (900, 1203), 255, -1)
    cv2.rectangle(binary, (400, 1195), (1400, 1235), 255, -1)
    line = Line(words=[_word("texto", 400, 1195, 1400, 1235)], bbox=(400, 1195, 1400, 1235))
    rules = detect_rules(binary, 1000, 1400, [line])
    assert rules == [], f"fragmento que comparte fila con texto no es filete: {rules}"


def test_detect_rules_keeps_rule_overlapping_line_bbox():
    """El filete real de la nota al pie (p8) queda DENTRO del bbox de la primera
    línea de la nota (el OCR traga el filete): debe detectarse igualmente porque
    es la única tinta de sus filas."""
    import cv2
    import numpy as np

    from bookrebuilder.core.layout import Line, detect_rules

    binary = np.zeros((1400, 1000), np.uint8)
    cv2.rectangle(binary, (100, 1180), (900, 1183), 255, -1)
    cv2.putText(binary, "1 nota al pie de pagina", (100, 1230), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    line = Line(words=[_word("1 nota al pie", 100, 1175, 900, 1240)], bbox=(100, 1175, 900, 1240))
    rules = detect_rules(binary, 1000, 1400, [line])
    assert len(rules) == 1
    assert abs(rules[0].bbox[1] - 1180) <= 2


def test_detect_rules_unclaimed_text_line_produces_no_rules():
    """Línea de texto SIN reclamar por el OCR (existing vacío): sus fragmentos
    comparten fila con el resto de la línea -> 0 filetes (R10)."""
    import cv2
    import numpy as np

    from bookrebuilder.core.layout import detect_rules

    binary = np.zeros((1400, 1000), np.uint8)
    for y in range(300, 340, 4):
        cv2.putText(binary, "parrafo de texto normal del libro", (100, y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    rules = detect_rules(binary, 1000, 1400, [])
    assert rules == [], f"texto no reclamado no debe producir filetes: {rules}"


def test_detect_rules_relaxed_width_for_near_solid():
    """Componente casi sólido (relleno >= 90%) y corto: ancho mínimo relajado
    (2% de la página) para recuperar filetes reales troceados."""
    import cv2
    import numpy as np

    from bookrebuilder.core.layout import _is_rule_component, detect_rules

    binary = np.zeros((1400, 1000), np.uint8)
    cv2.rectangle(binary, (100, 700), (129, 702), 255, -1)
    rules = detect_rules(binary, 1000, 1400, [])
    assert len(rules) == 1, "segmento casi sólido de 3% del ancho debe ser filete"
    assert _is_rule_component(30, 3, 90, 1000, 1400) is True
    assert _is_rule_component(30, 3, 45, 1000, 1400) is False, "relleno 50% no basta (>50%)"
    assert _is_rule_component(30, 3, 30, 1000, 1400) is False
    assert _is_rule_component(40, 3, 100, 1000, 1400) is False, "ancho < 5% y relleno 83% (no casi sólido)"
    assert _is_rule_component(60, 3, 120, 1000, 1400) is True, "ancho >= 5% con relleno > 50%"
    assert _is_rule_component(60, 40, 2400, 1000, 1400) is False, "demasiado alto"


def test_detect_rules_text_serifs_not_rules():
    """Invariante R10: una página de solo texto no produce filetes (los serifs
    quedan dentro de los bboxes de línea y se excluyen por solape)."""
    import cv2
    import numpy as np

    from bookrebuilder.core.layout import Line, detect_rules

    binary = np.zeros((1400, 1000), np.uint8)
    for y in range(300, 340, 4):
        cv2.putText(binary, "parrafo de texto normal del libro", (100, y + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.8, 255, 2)
    lines = [Line(words=[_word("parrafo de texto", 100, 290, 500, 360)], bbox=(100, 290, 500, 360))]
    rules = detect_rules(binary, 1000, 1400, lines)
    assert rules == [], f"serifs del texto no deben ser filetes: {rules}"


def test_italic_line_level_and_inline_word_level():
    """Cursiva a nivel de línea (proyección) Y por palabra incrustada (D10, con la
    misma proyección; el slant de borde izquierdo por palabra estaba invertido y se
    retiró en el paso 3, pero la proyección por palabra separa bien: medido 0,20 en
    la palabra cursiva y 0,00 en las rectas). Una línea cursiva entera queda cursiva
    en todas sus palabras."""
    import numpy as np

    h, w = 800, 600
    binary = np.zeros((h, w), np.uint8)
    for y in range(300, 330):
        binary[y, 100:180] = 255
        x = 250 - int((y - 300) * 0.3)
        binary[y, x : x + 30] = 255
    for y in range(500, 570):
        x = 200 - int((y - 500) * 0.6)
        binary[y, x : x + 160] = 255
    words = [
        _word("recta", 100, 295, 180, 335),
        _word("incrustada", 220, 295, 280, 335),
        _word("linea", 150, 495, 230, 575),
        _word("cursiva", 240, 495, 360, 575),
    ]
    ocr = OcrPage(words=words, img_w=w, img_h=h)
    layout = build_layout(ocr, binary=binary, min_conf=40.0)
    flags = {ln.text: (ln.italic, [wd.italic for wd in ln.words]) for b in layout.blocks for ln in b.lines}
    ln_a = next(v for k, v in flags.items() if "recta" in k)
    ln_b = next(v for k, v in flags.items() if "cursiva" in k)
    assert ln_a[0] is False, "línea recta no se marca entera"
    flags_a = dict(
        zip(
            [wd.text for ln in layout.blocks for ln in ln.lines if "recta" in ln.text for wd in ln.words],
            ln_a[1],
            strict=True,
        )
    )
    assert flags_a.get("incrustada") is True, "palabra cursiva incrustada detectada por palabra"
    assert flags_a.get("recta") is False
    assert ln_b[0] is True and all(ln_b[1]), "línea cursiva entera: todas sus palabras en cursiva"


def test_footnote_region_single_block_y_order():
    """Paso 5 (D7): todas las líneas de nota al pie quedan en UN bloque, ordenadas
    solo por y (nunca por columnas) y al final del orden de lectura."""
    words = []
    for y in range(100, 500, 40):
        words += [_word(f"cuerpo{i}", 100 + i * 70, y, 160 + i * 70, y + 28) for i in range(4)]
    words += [
        _word("1", 100, 660, 115, 678),
        _word("primera", 125, 660, 200, 678),
        _word("linea", 210, 660, 260, 678),
        _word("segunda", 100, 690, 170, 708),
        _word("linea", 180, 690, 230, 708),
        _word("tercera", 300, 720, 380, 738),
    ]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    fn_blocks = [b for b in layout.blocks if any(ln.kind == "footnote" for ln in b.lines)]
    assert len(fn_blocks) == 1, f"la nota debe ser un único bloque: {len(fn_blocks)}"
    fn = fn_blocks[0]
    ys = [ln.bbox[1] for ln in fn.lines]
    assert ys == sorted(ys), f"dentro de la nota solo se ordena por y: {ys}"
    assert all(ln.kind == "footnote" for ln in fn.lines)
    assert layout.blocks[-1] is fn, "la nota va al final del orden de lectura"


def test_footnote_y_order_even_in_two_column_body():
    """Con cuerpo a dos columnas, la nota sigue yendo al final y ordenada solo por y
    (la línea de x=400 no debe saltar antes que la de x=50 por el sort de columnas)."""
    words = []
    for y in range(100, 400, 40):
        words += [_word(f"izq{i}", 50 + i * 60, y, 100 + i * 60, y + 28) for i in range(3)]
        words += [_word(f"der{i}", 350 + i * 60, y, 400 + i * 60, y + 28) for i in range(3)]
    words += [_word("nota", 50, 660, 120, 678), _word("pie", 130, 660, 180, 678)]
    words += [_word("otra", 400, 690, 470, 708), _word("linea", 480, 690, 530, 708)]
    ocr = OcrPage(words=words, img_w=600, img_h=800)
    layout = build_layout(ocr, binary=None, min_conf=40.0)
    fn_blocks = [b for b in layout.blocks if any(ln.kind == "footnote" for ln in b.lines)]
    assert len(fn_blocks) == 1
    ys = [ln.bbox[1] for ln in fn_blocks[0].lines]
    assert ys == sorted(ys) and ys[0] < 700, f"orden por y dentro de la nota: {ys}"
    assert layout.blocks[-1] is fn_blocks[0]


def test_mark_bold_real_bold_word_not_short_noise():
    """La negrita real (palabra larga y densa) se detecta; una palabra corta
    gruesa ('de') es ruido de escaneo y NO se marca (len >= 6 + contraste de relleno)."""
    import cv2
    import numpy as np

    from bookrebuilder.core.layout import group_lines, mark_bold

    binary = np.zeros((240, 900), np.uint8)

    def put(text, x, y, thick):
        cv2.putText(binary, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 1.0, 255, thick)
        tw, th = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 1.0, thick)[0]
        return RawWord(text=text, x0=x, y0=y - th, x1=x + tw, y1=y + 5, conf=95.0)

    words = []
    x = 50
    for text, thick in (("texto", 2), ("normal", 2), ("de", 5), ("prueba", 2)):
        w = put(text, x, 100, thick)
        words.append(w)
        x += w.w + 18
    x = 50
    for text, thick in (("muy", 2), ("importante", 5)):
        w = put(text, x, 170, thick)
        words.append(w)
        x += w.w + 18
    # la negrita real engrosa los glifos de verdad: dilatar el recorte de la palabra
    imp = next(w for w in words if w.text == "importante")
    crop = binary[imp.y0 : imp.y1, imp.x0 : imp.x1]
    binary[imp.y0 : imp.y1, imp.x0 : imp.x1] = cv2.dilate(crop, np.ones((5, 5), np.uint8))
    lines = group_lines(words)
    mark_bold(lines, binary, body_font_px=30.0)
    by_text: dict[str, list[bool]] = {}
    for ln in lines:
        for w in ln.words:
            by_text.setdefault(w.text, []).append(w.bold)
    assert by_text["importante"] == [True], "palabra larga en negrita real -> bold"
    assert by_text["de"] == [False], "palabra corta gruesa (ruido) -> no bold"
    assert by_text["texto"] == [False] and by_text["normal"] == [False] and by_text["prueba"] == [False]


def test_single_column_with_indented_outlier_has_no_boundaries():
    """Una página de una columna con alguna línea sangrada o centrada no debe
    detectar columnas fantasma (reordenaban la lectura, vidal p2)."""
    from bookrebuilder.core.layout import _detect_column_boundaries

    def ln(x0, y0, x1):
        return Line(words=[_word("txt", x0, y0, x1, y0 + 20)], bbox=(x0, y0, x1, y0 + 20), font_px=20.0, kind="body")

    lines = [ln(400, 100 + i * 30, 2100) for i in range(30)]
    lines.append(ln(600, 40, 2100))  # sangría suelta
    lines.append(ln(1400, 70, 1800))  # línea suelta centrada
    assert _detect_column_boundaries(lines, 2277) == []


def test_two_real_columns_detected():
    from bookrebuilder.core.layout import _detect_column_boundaries

    def ln(x0, y0, x1):
        return Line(words=[_word("txt", x0, y0, x1, y0 + 20)], bbox=(x0, y0, x1, y0 + 20), font_px=20.0, kind="body")

    lines = [ln(100, 100 + i * 30, 1000) for i in range(20)] + [ln(1200, 100 + i * 30, 2100) for i in range(20)]
    bounds = _detect_column_boundaries(lines, 2277)
    assert len(bounds) == 1 and 500 < bounds[0] < 700  # punto medio del hueco


def test_proj_slant_upright_with_accents_is_not_italic():
    """Regresión vidal: texto recto con acentos (É, è, ç) daba falsas cursivas con
    el slant de borde izquierdo; por proyección vertical da theta ~ 0."""
    import pymupdf

    from bookrebuilder.core.layout import _line_slant

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "quelles proportions numériques en É è ç occupe-t-elle", fontname="tiro", fontsize=11)
    page.insert_text((72, 140), "ligne vraiment en cursiva du paragraphe entier ici", fontname="tiit", fontsize=11)
    pix = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
    binary = (arr < 128).astype(np.uint8) * 255
    s = 300 / 72
    t_recta = _line_slant(binary, (int(70 * s), int(88 * s), int(520 * s), int(106 * s)))
    t_cursiva = _line_slant(binary, (int(70 * s), int(128 * s), int(520 * s), int(146 * s)))
    assert t_recta is not None and t_recta < 0.10, f"recta con acentos: {t_recta}"
    assert t_cursiva is not None and t_cursiva >= 0.15, f"cursiva real: {t_cursiva}"


def test_word_level_italic_detected_in_upright_line():
    """D10: cursiva incrustada en línea recta ('geographisch-statistische' en una
    nota al pie). La proyección por palabra la detecta (medido: 0,20) mientras el
    resto de palabras rectas miden 0,00."""
    import pymupdf

    from bookrebuilder.core.layout import group_lines, mark_italic

    doc = pymupdf.open()
    page = doc.new_page(width=595, height=842)
    page.insert_text((72, 100), "le titre ", fontname="tiro", fontsize=11)
    x = 72 + pymupdf.Font(fontname="tiro").text_length("le titre ", fontsize=11)
    page.insert_text((x, 100), "geographisch-statistische", fontname="tiit", fontsize=11)
    x += pymupdf.Font(fontname="tiit").text_length("geographisch-statistische", fontsize=11)
    page.insert_text((x, 100), " et la suite du texte", fontname="tiro", fontsize=11)
    pix = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width)
    binary = (arr < 128).astype(np.uint8) * 255
    s = 300 / 72
    words = [
        RawWord(text=w[4], x0=int(w[0] * s), y0=int(w[1] * s), x1=int(w[2] * s), y1=int(w[3] * s), conf=100.0)
        for w in page.get_text("words")
    ]
    lines = group_lines(words)
    mark_italic(lines, binary)
    flags = {w.text: w.italic for ln in lines for w in ln.words}
    assert flags.get("geographisch-statistische") is True
    assert flags.get("le") is False and flags.get("suite") is False and flags.get("texte") is False


def test_rule_candidate_inside_word_box_is_rejected():
    """La parte alta de un número de índice ('411') a baja resolución forma una
    franja horizontal fina: no es un filete porque cae dentro de una palabra OCR."""
    from bookrebuilder.core.layout import _inside_word
    from bookrebuilder.core.model import Line, RawWord

    word = RawWord(text="411", x0=2709, y0=3955, x1=2819, y1=4022, conf=90)
    line = Line(words=[word], bbox=(2709, 3955, 2819, 4022))
    assert _inside_word((2736, 3960, 2812, 3967), [line])
    # un filete de nota al pie bajo el texto (fuera de toda palabra) se conserva
    assert not _inside_word((300, 4100, 900, 4104), [line])
