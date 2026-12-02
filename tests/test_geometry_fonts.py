"""Tests de conversión de coordenadas píxel↔puntos y de resolución de fuentes."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from bookrebuilder.core.fonts import resolve_font_set
from bookrebuilder.core.renderer import PageImage


def test_page_image_coordinate_mapping():
    img = PageImage(img=np.zeros((3508, 2480, 3), np.uint8), sx=72 / 300, sy=72 / 300, dpi=300.0)
    assert img.x_pt(2480) == pytest.approx(595.2)
    assert img.y_pt(3508) == pytest.approx(841.92)
    r = img.rect_pt((100, 200, 300, 260))
    assert (r.x0, r.y0, r.x1, r.y1) == pytest.approx((24.0, 48.0, 72.0, 62.4))


def test_page_image_pack_unpack():
    arr = np.full((200, 100, 3), 128, np.uint8)
    img = PageImage(img=arr, sx=1.0, sy=1.0)
    img.pack()
    assert img.img is None
    back = img.color()
    assert back.shape == (200, 100, 3)
    assert back[0, 0, 0] > 100


def test_resolve_font_set_from_dirs():
    fonts_dir = Path.home() / ".local/share/fonts"
    if not fonts_dir.is_dir() or not any(fonts_dir.glob("*.ttf")):
        import pytest

        pytest.skip("no hay fuentes de prueba en el sistema")
    fs = resolve_font_set("DejaVu Serif", extra_dirs=(fonts_dir,))
    assert fs.regular is not None and fs.regular.is_file()
    assert fs.bold is not None
    assert fs.file_for(bold=True).name.endswith("Bold.ttf")


def test_resolve_unknown_family_falls_back():
    fs = resolve_font_set("FuenteQueNoExiste12345", extra_dirs=(Path.home() / ".local/share/fonts",))
    if fs.regular is None:
        assert fs.embedded is False
    else:
        assert fs.regular.is_file()
