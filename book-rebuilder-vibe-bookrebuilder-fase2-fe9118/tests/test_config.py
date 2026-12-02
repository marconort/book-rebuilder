"""Tests de configuración: rangos de páginas, presets de modo y TOML."""

from __future__ import annotations

import pytest

from bookrebuilder.core.config import JobConfig, format_page_set, parse_page_range


def test_parse_page_range_simple():
    assert parse_page_range("1,3-5,10-20") == {1, 3, 4, 5, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20}


def test_parse_page_range_invalid():
    with pytest.raises(ValueError):
        parse_page_range("5-2")
    with pytest.raises(ValueError):
        parse_page_range("")


def test_format_page_set_roundtrip():
    pages = {1, 2, 3, 5, 7, 8, 9}
    assert format_page_set(pages) == "1-3,5,7-9"
    assert parse_page_range(format_page_set(pages)) == pages


def test_resolved_applies_mode_presets(tmp_path):
    cfg = JobConfig(input_path=tmp_path / "in.pdf", mode="aggressive")
    r = cfg.resolved()
    assert r.min_word_conf == 30.0
    assert r.page_min_conf == 55.0
    assert r.output_path.name == "in-reconstruido.pdf"


def test_resolved_quality_preset(tmp_path):
    cfg = JobConfig(input_path=tmp_path / "in.pdf", quality="high")
    assert cfg.resolved().image_quality == 92


def test_resolved_bad_mode(tmp_path):
    with pytest.raises(ValueError):
        JobConfig(input_path=tmp_path / "in.pdf", mode="inventado").resolved()


def test_from_toml(tmp_path):
    cfg_file = tmp_path / "job.toml"
    cfg_file.write_text(
        '[job]\ninput_path = "libro.pdf"\nlanguage = "spa"\npages = "1-10"\nmode = "conservative"\n',
        encoding="utf-8",
    )
    cfg = JobConfig.from_toml(cfg_file, input_path=tmp_path / "libro.pdf")
    assert cfg.language == "spa"
    assert cfg.pages == set(range(1, 11))
    assert cfg.mode == "conservative"
