"""Tests del parseo TSV del motor Tesseract (con datos de ejemplo, sin binario)."""

from __future__ import annotations

from bookrebuilder.core.ocr.tesseract_engine import parse_tsv

TSV_SAMPLE = """level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext
1\t1\t0\t0\t0\t0\t0\t0\t2480\t3508\t0\t
2\t1\t1\t0\t0\t0\t100\t100\t500\t80\t0\t
3\t1\t1\t1\t0\t0\t100\t100\t500\t40\t0\t
4\t1\t1\t1\t1\t0\t100\t100\t500\t40\t0\t
5\t1\t1\t1\t1\t1\t100\t100\t120\t30\t96.5\tHola
5\t1\t1\t1\t1\t2\t230\t100\t150\t30\t88.0\tmundo
5\t1\t1\t1\t2\t1\t100\t150\t200\t32\t-1\t
"""


def test_parse_tsv_words():
    page = parse_tsv(TSV_SAMPLE, img_w=2480, img_h=3508)
    assert len(page.words) == 2
    w0, w1 = page.words
    assert w0.text == "Hola"
    assert (w0.x0, w0.y0, w0.x1, w0.y1) == (100, 100, 220, 130)
    assert w0.conf == 96.5
    assert w0.block_hint == 1 and w0.line_hint == 1
    assert w1.text == "mundo" and w1.conf == 88.0
    assert page.img_w == 2480
    assert abs(page.mean_conf - 92.25) < 1e-6


def test_parse_tsv_empty():
    page = parse_tsv("level\tpage_num\n1\t1\n", img_w=100, img_h=100)
    assert page.words == []
    assert page.mean_conf == 0.0
