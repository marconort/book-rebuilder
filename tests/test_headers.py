"""Cabeceras: plantillas por SECCIÓN confirmadas por repetición, que REPARAN.

Casos reales de la auditoría de las pruebas 14/15 (libro con sumario, extracto
no contiguo: p3=12, p4=13, p6=16, p7=17, p8=18):
- 'sboct' / 'sbocé' -> 'shock' por la plantilla sana de las otras páginas;
- 'Sumario 13' (sección vista una sola vez) se ACEPTA, no se rechaza;
- 'Agradecimientos' con el número convertido en basura -> 17 por la secuencia
  de las páginas vecinas; nunca se acepta una limpieza que pierda dígitos;
- '22 Ladoctrina del shock' (capa sin espacio) -> '22 La doctrina del shock';
- dobles espacios fuera.
"""

from __future__ import annotations

from bookrebuilder.core.headers import apply_header_model, build_header_model, first_number, plantilla
from bookrebuilder.core.model import Block, Line, PageLayout, RawWord

# (índice, [(palabra, conf)]) tal como los leyó el OCR propio en la prueba 16
OCR_SAMPLES = [
    (2, [("12", 97), ("La", 93), ("doctrina", 30), ("del", 91), ("shocé", 79)]),
    (3, [("Sumario", 94), ("13", 97)]),
    (5, [("16", 92), ("La", 58), ("doctrina", 82), ("del", 92), ("shoct", 12)]),
    (6, [("Agradecimientos", 96), ("...", 35), ("=-./", 16)]),
    (7, [("18", 89), ("La", 50), ("doctrina", 89), ("del", 96), ("shock", 90)]),
]


def _hdr(words, bbox=(100, 50, 700, 68), font_px=20.0) -> Line:
    ws = [
        RawWord(text=t, x0=100 + 80 * k, y0=50, x1=170 + 80 * k, y1=68, conf=float(c)) for k, (t, c) in enumerate(words)
    ]
    return Line(words=ws, bbox=bbox, font_px=font_px, kind="header")


def _layout(lines: list[Line]) -> PageLayout:
    return PageLayout(blocks=[Block(lines=lines, bbox=(0, 0, 800, 900))], img_w=1000, img_h=1400, body_font_px=20.0)


def _apply(words, index, model):
    line = _hdr(words)
    fb: list = []
    notes = apply_header_model(_layout([line]), index, model, fb)
    return line.text, fb, notes


def test_plantilla_y_first_number():
    assert plantilla("16 La doctrina  del shock") == "n la doctrina del shock"
    assert first_number("Agradecimientos 17") == "17"
    assert first_number("sin numero") == ""


def test_seccion_confirmada_con_lectura_canonica_por_voto_y_confianza():
    model = build_header_model(OCR_SAMPLES)
    assert model is not None
    shapes = [t.shape for t in model.sections]
    assert shapes == ["n la doctrina del shock"], "solo la sección vista >= 2 veces es plantilla, en orden de lectura"


def test_repara_sboct_y_sboce_con_la_plantilla():
    model = build_header_model(OCR_SAMPLES)
    for broken in ("shocé", "sboct", "sbocé"):
        text, fb, notes = _apply([("12", 97), ("La", 93), ("doctrina", 80), ("del", 91), (broken, 40)], 2, model)
        assert text == "12 La doctrina del shock", broken
        assert fb == []
        assert any("reparada" in n for n in notes)


def test_sumario_13_se_acepta():
    model = build_header_model(OCR_SAMPLES)
    text, fb, notes = _apply([("Sumario", 94), ("13", 97)], 3, model)
    assert text == "Sumario 13"
    assert fb == [] and not any("REVISAR" in n for n in notes)


def test_numero_basura_se_completa_con_la_secuencia_sin_perder_digitos():
    model = build_header_model(OCR_SAMPLES)
    assert model.expected_number(6) == 17  # vecinos p6=16 (índice 5) y p8=18 (índice 7) contiguos
    text, fb, _ = _apply([("Agradecimientos", 96), ("1/", 40)], 6, model)
    assert text == "Agradecimientos 17"
    assert fb == []


def test_limpieza_que_pierde_digitos_no_se_acepta():
    model = build_header_model(OCR_SAMPLES)
    assert model.expected_number(3) is None  # 12 y 16 no son contiguos para los índices 2 y 5
    text, fb, notes = _apply([("Prefacio", 95), ("1/3", 30)], 3, model)
    assert "1" in text and "3" in text, "nunca '1': el texto no pierde dígitos"
    assert fb, "sin número fiable ni secuencia, la cabecera dudosa va a imagen"
    assert any("REVISAR" in n for n in notes)


def test_capa_sin_espacio_se_repara_y_dobles_espacios_fuera():
    layer = [
        (i, [(t, 100.0) for t in txt.split()])
        for i, txt in [
            (1, "16 La doctrina del shock"),
            (2, "Agradecimientos 17"),
            (3, "18 La doctrina del shock"),
            (4, "Agradecimientos 19"),
            (7, "22 Ladoctrina del shock"),
        ]
    ]
    model = build_header_model(layer)
    text, fb, _ = _apply([("22", 100), ("Ladoctrina", 100), ("del", 100), ("shock", 100)], 7, model)
    assert text == "22 La doctrina del shock" and fb == []
    text, _, _ = _apply([("20", 100), ("La", 100), ("doctrina", 100), ("del ", 100), ("shock", 100)], 5, model)
    assert text == "20 La doctrina del shock"
    assert "  " not in text


def test_seccion_de_una_sola_cabecera_rota_no_es_plantilla():
    model = build_header_model([(0, "Sumario 3"), (2, "del doctrina la 5 shock")])
    assert model is not None and model.sections == []


def test_titulos_grandes_no_se_tocan():
    model = build_header_model(OCR_SAMPLES)
    title = _hdr([("AGRADECIMIENTOS", 96)], bbox=(100, 50, 700, 90), font_px=40.0)
    fb: list = []
    assert apply_header_model(_layout([title]), 6, model, fb) == []
    assert title.text == "AGRADECIMIENTOS" and fb == []


def test_sin_modelo_cabecera_limpia_se_conserva_y_sucia_se_limpia_sin_perder_digitos():
    text, fb, _ = _apply([("Sumario", 94), ("13", 97)], 3, None)
    assert text == "Sumario 13" and fb == []
    text, fb, _ = _apply([("_", 50), ("21", 95)], 2, None)
    assert text == "21" and fb == []


def test_folio_corregido_por_secuencia():
    model = build_header_model(OCR_SAMPLES)
    pn = Line(words=[RawWord("..", 400, 1300, 460, 1320, 30.0)], bbox=(400, 1300, 460, 1320), kind="page_number")
    apply_header_model(_layout([pn]), 6, model, [])
    assert pn.text == "17"
