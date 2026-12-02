"""Regresión de alineación: un escaneo torcido (deskew) no debe desplazar el texto
reconstruido respecto al marco original de la página (las coordenadas OCR se
deshacen con unrotate_ocr)."""

from __future__ import annotations

import cv2
import numpy as np
import pymupdf

from bookrebuilder.core.config import JobConfig
from bookrebuilder.core.pipeline import run_job
from tests.conftest import make_text_pdf, scanify


def _rotate_scan(src_pdf, dst_pdf, angle_deg: float) -> None:
    src = pymupdf.open(src_pdf)
    out = pymupdf.open()
    for page in src:
        xref = page.get_images(full=True)[0][0]
        pix = pymupdf.Pixmap(src, xref)
        if pix.n > 3:
            pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
        arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)[:, :, :3]
        h, w = arr.shape[:2]
        m = cv2.getRotationMatrix2D((w / 2, h / 2), angle_deg, 1.0)
        rot = cv2.warpAffine(arr, m, (w, h), borderValue=(255, 255, 255))
        ok, buf = cv2.imencode(".jpg", cv2.cvtColor(rot, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 90])
        npage = out.new_page(width=page.rect.width, height=page.rect.height)
        npage.insert_image(npage.rect, stream=buf.tobytes())
    out.save(str(dst_pdf))
    out.close()
    src.close()


def test_skewed_scan_keeps_original_alignment(tmp_path):
    text_pdf = tmp_path / "original.pdf"
    scan_pdf = tmp_path / "escaneado.pdf"
    skewed_pdf = tmp_path / "torcido.pdf"
    out_pdf = tmp_path / "salida.pdf"
    pages = []
    for i in range(1, 5):
        lines = [(f"Cabecera {i}", 72.0, 50.0, 11.0, True)]
        for j in range(1, 15):
            lines.append((f"Linea {j} del parrafo numero {i} con texto normal", 72.0, 120.0 + j * 20, 11.0, False))
        lines.append((str(i), 290.0, 800.0, 10.0, False))
        pages.append(lines)
    make_text_pdf(text_pdf, pages)
    scanify(text_pdf, scan_pdf)
    _rotate_scan(scan_pdf, skewed_pdf, 2.0)

    cfg = JobConfig(input_path=skewed_pdf, output_path=out_pdf, engine="auto", workers=2, overwrite=True)
    rep = run_job(cfg)
    assert rep.pages_image_fallback == 0

    with pymupdf.open(text_pdf) as ref, pymupdf.open(out_pdf) as out:
        for i in range(min(4, ref.page_count)):
            ref_words = [w for w in ref[i].get_text("words") if w[1] > 100 and w[0] < 200]
            ref_x0 = [min(w[0] for w in ref_words if abs(w[1] - y) < 3) for y in {round(w[1]) for w in ref_words}]
            ref_y0 = sorted({round(w[1]) for w in ref_words})
            out_lines = [
                (ln["bbox"][0], ln["bbox"][1])
                for b in out[i].get_text("dict")["blocks"]
                if b["type"] == 0
                for ln in b["lines"]
                if ln["bbox"][1] > 100 and ln["bbox"][0] < 200 and " ".join(s["text"] for s in ln["spans"]).strip()
            ]
            assert len(out_lines) >= 10, f"p{i + 1}: faltan líneas reconstruidas ({len(out_lines)})"
            dx = abs(float(np.median([ln[0] for ln in out_lines])) - float(np.median(ref_x0)))
            out_y0 = sorted({round(ln[1]) for ln in out_lines})
            dy = abs(float(np.median(out_y0[: len(ref_y0)])) - float(np.median(ref_y0))) if ref_y0 else 0.0
            assert dx < 3.0, f"p{i + 1}: desplazamiento horizontal mediano {dx:.1f}pt (deskew no compensado)"
            assert dy < 3.0, f"p{i + 1}: desplazamiento vertical mediano {dy:.1f}pt"
