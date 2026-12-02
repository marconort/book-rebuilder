"""Motor OCR Tesseract (por defecto): ejecuta el binario ``tesseract`` y parsea
su salida TSV, que incluye jerarquía bloque/párrafo/línea, caja y confianza de
cada palabra.
"""

from __future__ import annotations

import csv
import io
import shutil
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np

from ..model import OcrPage, RawWord


def parse_tsv(tsv_text: str, img_w: int, img_h: int, engine: str = "tesseract") -> OcrPage:
    """Parsea la salida TSV de Tesseract (nivel 5 = palabras) a un ``OcrPage``."""
    words: list[RawWord] = []
    reader = csv.DictReader(io.StringIO(tsv_text), delimiter="\t", quoting=csv.QUOTE_NONE)
    for row in reader:
        try:
            if int(row.get("level") or 0) != 5:
                continue
            text = (row.get("text") or "").strip()
            if not text:
                continue
            conf = float(row.get("conf") or -1)
            x, y = int(row["left"]), int(row["top"])
            w, h = int(row["width"]), int(row["height"])
            words.append(
                RawWord(
                    text=text,
                    x0=x,
                    y0=y,
                    x1=x + w,
                    y1=y + h,
                    conf=conf,
                    block_hint=int(row.get("block_num") or 0),
                    line_hint=int(row.get("line_num") or 0),
                )
            )
        except (ValueError, KeyError):
            continue
    return OcrPage(words=words, img_w=img_w, img_h=img_h, engine=engine)


class TesseractEngine:
    """Ejecuta Tesseract como subproceso produciendo TSV."""

    name = "tesseract"

    def __init__(self, tesseract_cmd: str = "tesseract", psm: int = 3, oem: int = 1):
        self.cmd = tesseract_cmd
        self.psm = psm
        self.oem = oem

    @staticmethod
    def available() -> bool:
        return shutil.which("tesseract") is not None

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        if not self.available():
            raise RuntimeError("El binario 'tesseract' no está instalado o no está en el PATH")
        h, w = image_bgr.shape[:2]
        with tempfile.TemporaryDirectory(prefix="bookrebuilder_ocr_") as tmp:
            img_path = Path(tmp) / "page.png"
            cv2.imwrite(str(img_path), image_bgr)
            proc = subprocess.run(
                [
                    self.cmd,
                    str(img_path),
                    "stdout",
                    "-l",
                    language,
                    "--oem",
                    str(self.oem),
                    "--psm",
                    str(psm if psm is not None else self.psm),
                    "tsv",
                ],
                capture_output=True,
                text=True,
            )
            if proc.returncode != 0:
                raise RuntimeError(f"tesseract falló (código {proc.returncode}): {proc.stderr[:400]}")
            return parse_tsv(proc.stdout, w, h, engine=self.name)
