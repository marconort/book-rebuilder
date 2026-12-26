"""Motor OCR opcional PaddleOCR (modelos PP-OCRv5/v6, multilingüe, todo local).

Rama "aplicación media" del estudio de PaddleOCR: un motor plugable más, sin
cambiar el ``auto`` (Tesseract sigue siendo la recomendación principal).

Hallazgos medidos en el desarrollo (documentados en INSTRUCCIONES-ITER7.md):

- ``PP-OCRv6`` (el modelo unificado de 50 lenguas latinas, el interesante para
  español/francés) casca con ruedas actuales de ``paddlepaddle`` (bug PIR en
  mkldnn). Por eso el init prueba v6 y cae a ``PP-OCRv5`` si falla.
- El detector de v5 pide ~9 GB de RAM si no se limita el lado largo de la
  imagen: se fija ``text_det_limit_side_len=960`` (nuestras páginas a 300 dpi
  miden ~3500 px).
- Las salidas son regiones de texto (polígonos), como RapidOCR: la conversión
  a líneas la hace ``layout`` geométricamente.
- Las puntuaciones son 0-1; se normalizan a 0-100 como el resto de motores.
"""

from __future__ import annotations

import importlib.util

import numpy as np

from ..model import OcrPage, RawWord


class PaddleOcrEngine:
    """Envuelve ``paddleocr.PaddleOCR`` en la interfaz común de motores."""

    name = "paddle"

    def __init__(self):
        if importlib.util.find_spec("paddleocr") is None or importlib.util.find_spec("paddle") is None:
            raise RuntimeError("paddleocr/paddlepaddle no están instalados (extra 'paddle')")
        self._ocr = self._build()

    @staticmethod
    def _build():
        import numpy as np
        from paddleocr import PaddleOCR

        common = dict(
            use_doc_orientation_classify=False,
            use_doc_unwarping=False,
            use_textline_orientation=False,
            enable_mkldnn=False,
            text_det_limit_side_len=960,
            text_det_limit_type="max",
        )
        # v6: modelo unificado multilingüe (50 lenguas latinas). Algunas ruedas de
        # paddlepaddle crean el modelo v6 pero fallan (o devuelven vacío) al
        # predecir (bug PIR medido): smoke test real antes de aceptarlo.
        probe = np.full((120, 500, 3), 250, np.uint8)
        import cv2

        cv2.putText(probe, "prueba", (20, 80), cv2.FONT_HERSHEY_SIMPLEX, 1.2, 20, 3)
        for version in ("PP-OCRv6", "PP-OCRv5"):
            try:
                ocr = PaddleOCR(ocr_version=version, **common)
                result = ocr.predict(probe)
                texts = (result[0].get("rec_texts", []) or []) if result else []
                if any("prueba" in t.lower() for t in texts):
                    return ocr
            except Exception:
                continue
        raise RuntimeError("PaddleOCR instalado pero ningún modelo (v6/v5) pasa el smoke test")

    @staticmethod
    def available() -> bool:
        return importlib.util.find_spec("paddleocr") is not None and importlib.util.find_spec("paddle") is not None

    def run(self, image_bgr: np.ndarray, language: str, psm: int | None = None) -> OcrPage:
        if image_bgr.ndim == 2:
            import cv2

            image_bgr = cv2.cvtColor(image_bgr, cv2.COLOR_GRAY2BGR)
        h, w = image_bgr.shape[:2]
        result = self._ocr.predict(image_bgr)
        words: list[RawWord] = []
        if result:
            page = result[0]
            texts = page.get("rec_texts", []) or []
            scores = page.get("rec_scores", []) or []
            polys = page.get("rec_polys", page.get("rec_boxes", [])) or []
            for text, score, poly in zip(texts, scores, polys, strict=False):
                pts = np.asarray(poly, dtype=float).reshape(-1, 2)
                words.append(
                    RawWord(
                        text=str(text).strip(),
                        x0=int(pts[:, 0].min()),
                        y0=int(pts[:, 1].min()),
                        x1=int(pts[:, 0].max()),
                        y1=int(pts[:, 1].max()),
                        conf=float(score) * 100.0,
                    )
                )
        return OcrPage(words=[word for word in words if word.text], img_w=w, img_h=h, engine=self.name)
