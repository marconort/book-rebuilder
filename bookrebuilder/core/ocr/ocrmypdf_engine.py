"""Motor OCR ocrmypdf: envuelve la imagen en un PDF de una página, ejecuta
``ocrmypdf`` (que aporta su preprocesado: deskew, limpieza, umbralado) y
extrae la capa de texto invisible resultante con coordenadas vía pymupdf — el
mismo mecanismo que reutilizar una capa OCR ya existente
(:func:`bookrebuilder.core.pdf_analyzer.ocr_from_pdf_layer`).

Las coordenadas del PDF de salida (puntos) se pasan a píxeles de la imagen
original con la escala del dpi lógico usado al envolver la imagen.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np

from ..model import OcrPage

_WRAP_DPI = 300.0
_TIMEOUT_S = 900


class OcrMyPdfEngine:
    """Ejecuta ``ocrmypdf`` como subproceso sobre un PDF temporal de una página."""

    name = "ocrmypdf"

    def __init__(self, ocrmypdf_cmd: str = "ocrmypdf", extra_args: tuple[str, ...] = ()):
        self.cmd = ocrmypdf_cmd
        self.extra_args = extra_args

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        import pymupdf

        from ..pdf_analyzer import ocr_from_pdf_layer

        h, w = image_bgr.shape[:2]
        rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
        ok, buf = cv2.imencode(".png", rgb)
        if not ok:
            raise RuntimeError("no se pudo codificar la imagen para ocrmypdf")
        doc = pymupdf.open()
        page = doc.new_page(width=w * 72.0 / _WRAP_DPI, height=h * 72.0 / _WRAP_DPI)
        page.insert_image(page.rect, stream=buf.tobytes())
        with tempfile.TemporaryDirectory(prefix="bookrebuilder_ocrmypdf_") as td:
            inp = Path(td) / "in.pdf"
            outp = Path(td) / "out.pdf"
            doc.save(str(inp))
            doc.close()
            base = [
                self.cmd,
                "-l",
                language,
                "--skip-text",
                "--output-type",
                "pdf",
                "--quiet",
                *self.extra_args,
                str(inp),
                str(outp),
            ]
            cmd = base if psm is None else base[:-2] + ["--tesseract-args", f"--psm {psm}", str(inp), str(outp)]
            try:
                subprocess.run(cmd, check=True, capture_output=True, timeout=_TIMEOUT_S)
            except subprocess.CalledProcessError:
                if psm is None:
                    raise
                # la versión instalada no admite --tesseract-args: reintento sin psm
                subprocess.run(base, check=True, capture_output=True, timeout=_TIMEOUT_S)
            with pymupdf.open(str(outp)) as odoc:
                work = SimpleNamespace(ox=0.0, oy=0.0, sx=72.0 / _WRAP_DPI, sy=72.0 / _WRAP_DPI, w=w, h=h)
                ocr = ocr_from_pdf_layer(odoc[0], work)
            if ocr is None:
                return OcrPage(words=[], img_w=w, img_h=h, engine=self.name)
            ocr.engine = self.name
            return ocr


def ocrmypdf_available() -> bool:
    return shutil.which("ocrmypdf") is not None
