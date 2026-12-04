"""Modelo estructural del documento (Tarea 5 de la auditoría, PR #2).

Antes de reconstruir, un libro se modela a partir de una muestra de páginas ya
OCR: plantillas de cabecera por paridad y secuencia de folios (HeaderModel),
tamaño de cuerpo GLOBAL (mediana de font_px de la muestra, no por página) y
caja de texto común (márgenes, en fracciones de página). Las páginas que se
procesan después se clasifican con esos priors en lugar de umbrales absolutos
por página.

Reglas: el modelo registra su propia confianza (nº de muestras y quórum de
cabeceras); una página que contradiga el modelo (apertura de capítulo sin
cabecera, página sin folio) es una excepción justificada (se conserva como
imagen esa región), nunca se fuerza la plantilla.
"""

from __future__ import annotations

from dataclasses import dataclass
from statistics import median

import numpy as np

from .headers import MAX_SAMPLES, HeaderModel, build_header_model


@dataclass
class DocumentModel:
    """Priors del documento en la escala de píxeles del OCR."""

    header: HeaderModel | None = None
    body_font_px: float = 0.0
    text_box: tuple[float, float, float, float] | None = None  # fracciones (x0, y0, x1, y1)
    n_samples: int = 0

    @property
    def confidence(self) -> float:
        """Confianza del modelo: 0 sin muestras, ~1 con >= 8 muestras y quórum
        de cabeceras conseguido."""
        conf = min(1.0, self.n_samples / MAX_SAMPLES)
        if self.header is not None and self.header.templates:
            conf = min(1.0, conf + 0.25)
        if self.body_font_px > 0:
            conf = min(1.0, conf + 0.1)
        return conf


def build_document_model(samples: list[dict]) -> DocumentModel:
    """Construye el modelo a partir de muestras: dicts con ``index``,
    ``header_text``, ``body_font_px`` y ``box`` (fracciones de página)."""
    header = build_header_model(
        [(s["index"], s.get("header_words") or s["header_text"]) for s in samples if s.get("header_text")]
    )
    fonts = [s["body_font_px"] for s in samples if s.get("body_font_px", 0.0) > 0]
    body = float(median(fonts)) if fonts else 0.0
    boxes = [s["box"] for s in samples if s.get("box")]
    if boxes:
        arr = np.asarray(boxes, dtype=float)
        text_box = tuple(float(np.percentile(arr[:, k], 5 if k < 2 else 95)) for k in range(4))
    else:
        text_box = None
    return DocumentModel(header=header, body_font_px=body, text_box=text_box, n_samples=len(samples))
