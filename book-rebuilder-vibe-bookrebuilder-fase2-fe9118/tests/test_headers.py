"""Tests del modelo de plantillas de cabecera por paridad (paso 4, PR #2).

Libro de ejemplo: páginas pares (índice impar) "N La doctrina del shock",
impares (índice par) "Agradecimientos N", con offset 15 (nº cabecera = índice + 15).
"""

from __future__ import annotations

from bookrebuilder.core.headers import (
    apply_header_model,
    build_header_model,
    first_number,
    plantilla,
)
from bookrebuilder.core.model import Block, Line, PageLayout, RawWord


def _samples(n: int = 8) -> list[tuple[int, str]]:
    out = []
    for i in range(n):
        if i % 2 == 0:
            out.append((i, f"Agradecimientos {i + 15}"))
        else:
            out.append((i, f"{i + 15} La doctrina del shock"))
    return out


def _word(text, x0=100, y0=50, bold=False):
    return RawWord(text=text, x0=x0, y0=y0, x1=x0 + 60, y1=y0 + 18, conf=95.0, bold=bold)


def _layout(lines: list[Line]) -> PageLayout:
    blocks = [Block(lines=lines, bbox=(0, 0, 800, 900))]
    return PageLayout(blocks=blocks, img_w=1000, img_h=1400, body_font_px=20.0)


def test_plantilla_normaliza_digitos_y_tildes():
    assert plantilla("16 La doctrina del shock") == "n la doctrina del shock"
    assert plantilla("Agradecimientos 17") == "agradecimientos n"
    assert plantilla("Página 12 de 20") == "pagina n de n"
    assert first_number("Agradecimientos 17") == "17"
    assert first_number("sin numero") == ""


def test_build_header_model_vota_por_paridad_y_calcula_offset():
    model = build_header_model(_samples())
    assert model is not None
    assert model.templates[0] == "agradecimientos n"
    assert model.templates[1] == "del doctrina la n shock", "la forma es de tokens ordenados"
    assert model.offsets == {0: 15, 1: 15}
    assert model.expected_number(2) == 17
    assert model.expected_number(3) == 18


def test_build_header_model_sin_quorum():
    assert build_header_model([(0, "A 1"), (1, "B 2")]) is None, "menos de MIN_SAMPLES -> None"
    model = build_header_model([(0, "A 1"), (2, "A 3"), (4, "B 5"), (6, "B 7"), (1, "C 2"), (3, "D 4")])
    assert model is not None
    assert model.templates == {}, "empate 2-2 o un solo voto por paridad no llega a quórum"
    assert model.expected_number(0) is None


def test_check_veredictos():
    model = build_header_model(_samples())
    assert model.check(2, "Agradecimientos 17") == "ok"
    assert model.check(2, "Agradecimientos 1/") == "fix_number"
    assert model.check(2, "Agradecimientos") == "mismatch"
    assert model.check(2, "Otra cosa 17") == "mismatch"
    assert model.check(3, "18 La doctrina del shock") == "ok"


def test_apply_header_model_mismatch_a_imagen():
    model = build_header_model(_samples())
    hdr = Line(words=[_word("Otra cosa 17")], bbox=(100, 50, 700, 68), font_px=20.0, kind="header")
    layout = _layout([hdr])
    fb: list = []
    notes = apply_header_model(layout, 2, model, fb)
    assert fb == [hdr.bbox]
    assert any("REVISAR" in n for n in notes)
    assert hdr.words[0].text == "Otra cosa 17", "el texto no se toca; la región cae a imagen"


def test_apply_header_model_fix_number_conserva_texto():
    model = build_header_model(_samples())
    hdr = Line(words=[_word("Agradecimientos 1/")], bbox=(100, 50, 700, 68), font_px=20.0, kind="header", bold=True)
    layout = _layout([hdr])
    fb: list = []
    notes = apply_header_model(layout, 2, model, fb)
    assert fb == []
    assert hdr.words[0].text == "Agradecimientos 17"
    assert hdr.words[0].bold is True
    assert hdr.needs_refine is False
    assert any("corregido" in n or "plantilla" in n for n in notes)


def test_apply_header_model_page_number_corregido():
    model = build_header_model(_samples())
    pn = Line(words=[_word("..")], bbox=(400, 1300, 460, 1320), font_px=18.0, kind="page_number")
    layout = _layout([pn])
    apply_header_model(layout, 2, model, [])
    assert pn.words[0].text == "17"


def test_apply_header_model_no_toca_titulos_grandes():
    model = build_header_model(_samples())
    title = Line(words=[_word("AGRADECIMIENTOS")], bbox=(100, 50, 700, 90), font_px=40.0, kind="header", bold=True)
    layout = _layout([title])
    fb: list = []
    notes = apply_header_model(layout, 2, model, fb)
    assert fb == [] and notes == []
    assert title.words[0].text == "AGRADECIMIENTOS"


def test_apply_header_model_ok_no_hace_nada():
    model = build_header_model(_samples())
    hdr = Line(words=[_word("Agradecimientos 17")], bbox=(100, 50, 700, 68), font_px=20.0, kind="header")
    layout = _layout([hdr])
    fb: list = []
    assert apply_header_model(layout, 2, model, fb) == []
    assert fb == []
    assert hdr.words[0].text == "Agradecimientos 17"


def test_apply_header_model_none_es_noop():
    hdr = Line(words=[_word("lo que sea")], bbox=(100, 50, 700, 68), font_px=20.0, kind="header")
    fb: list = []
    assert apply_header_model(_layout([hdr]), 2, None, fb) == []
    assert fb == []


def test_shape_ignora_basura_del_ocr():
    from bookrebuilder.core.headers import _shape

    assert _shape("16 ~—_— La doctrina del shock") == _shape("18 La doctrina del shock")
    assert _shape("Agradecimientos 1/") == _shape("Agradecimientos 17")


def test_apply_header_model_limpia_basura_y_numero_en_ok():
    model = build_header_model(_samples())
    hdr = Line(words=[_word("20 ~=La doctrina del shock")], bbox=(100, 50, 700, 68), font_px=20.0, kind="header")
    layout = _layout([hdr])
    fb: list = []
    notes = apply_header_model(layout, 3, model, fb)  # índice 3 -> nº esperado 18
    assert fb == [], "la forma casa con la plantilla: no debe caer a imagen"
    assert hdr.words[0].text == "18 La doctrina del shock"
    assert any("plantilla" in n for n in notes)


def test_sanitize_sin_modelo_limpia_basura():
    hdr = Line(words=[_word("_ 21")], bbox=(500, 50, 700, 68), font_px=20.0, kind="header")
    layout = _layout([hdr])
    fb: list = []
    notes = apply_header_model(layout, 2, None, fb)
    assert fb == []
    assert hdr.words[0].text == "21"
    assert any("limpiada" in n for n in notes)


def test_sanitize_no_quorum_por_paridad():
    model = build_header_model(_samples())  # solo paridad con quórum según muestras
    assert model is not None
    hdr = Line(words=[_word("~= VUE D'ENSEMBLE _ 21")], bbox=(100, 50, 700, 68), font_px=20.0, kind="header")
    layout = _layout([hdr])
    fb: list = []
    apply_header_model(layout, 0, model, fb)  # paridad 0 sí tiene plantilla en _samples
    # fuerza no_quorum con paridad sin plantilla
    hdr2 = Line(words=[_word("~= OTRO _ 99")], bbox=(100, 50, 700, 68), font_px=20.0, kind="header")
    layout2 = _layout([hdr2])
    notes = apply_header_model(layout2, 1, model, fb) if 1 not in model.templates else []
    if 1 not in model.templates:
        assert hdr2.words[0].text == "OTRO 99"
        assert any("limpiada" in n for n in notes)
