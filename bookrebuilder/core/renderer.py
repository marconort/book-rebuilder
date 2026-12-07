"""Renderizado de páginas a imagen y conversión de coordenadas píxel↔puntos.

Prefiere extraer la imagen embebida a resolución nativa (más rápido y fiel);
si la página no tiene una imagen que cubra la página (o está rotada de forma
no trivial), la renderiza con PyMuPDF a ``dpi``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np
import pymupdf


@dataclass
class PageImage:
    """Imagen de una página en píxeles junto con el mapeo a puntos del PDF."""

    img: np.ndarray
    sx: float
    sy: float
    ox: float = 0.0
    oy: float = 0.0
    dpi: float = 300.0
    source: str = "rendered"
    raw_bytes: bytes | None = None
    _packed: bytes | None = None
    leaders: list = field(default_factory=list)  # guías de índice (leaders.LeaderRun), px de OCR

    @property
    def w(self) -> int:
        if self.img is not None:
            return self.img.shape[1]
        if self._packed is not None:
            arr = cv2.imdecode(np.frombuffer(self._packed, np.uint8), cv2.IMREAD_COLOR)
            return arr.shape[1]
        return 0

    @property
    def h(self) -> int:
        if self.img is not None:
            return self.img.shape[0]
        if self._packed is not None:
            arr = cv2.imdecode(np.frombuffer(self._packed, np.uint8), cv2.IMREAD_COLOR)
            return arr.shape[0]
        return 0

    def pack(self, quality: int = 95) -> None:
        """Comprime la imagen a JPEG en memoria y libera el array (ahorra RAM)."""
        if self.img is not None and self._packed is None:
            ok, buf = cv2.imencode(".jpg", self.img, [cv2.IMWRITE_JPEG_QUALITY, quality])
            if ok:
                self._packed = buf.tobytes()
            self.img = None

    def color(self) -> np.ndarray:
        """Devuelve la imagen BGR (descomprimiendo si se había comprimido)."""
        if self.img is not None:
            return self.img
        if self._packed is not None:
            arr = cv2.imdecode(np.frombuffer(self._packed, np.uint8), cv2.IMREAD_COLOR)
            self.img = arr
            return arr
        raise RuntimeError("PageImage sin contenido de imagen")

    def x_pt(self, x_px: float) -> float:
        return self.ox + x_px * self.sx

    def y_pt(self, y_px: float) -> float:
        return self.oy + y_px * self.sy

    def rect_pt(self, bbox: tuple[float, float, float, float]) -> pymupdf.Rect:
        x0, y0, x1, y1 = bbox
        return pymupdf.Rect(self.x_pt(x0), self.y_pt(y0), self.x_pt(x1), self.y_pt(y1))


def _largest_covering_image(doc: pymupdf.Document, page: pymupdf.Page):
    """Devuelve (xref, rect, raw_bytes) de la imagen que más cubre la página.

    Solo cuando esa imagen ES la página: una única imagen dibujada, sin
    máscara. Los PDF de capas (MRC, p. ej. Internet Archive) pintan un fondo
    borroso del que se ha borrado el texto y encima una máscara con las
    letras; tomar solo la imagen mayor daría el fondo sin texto. En esos
    casos se devuelve None y la página se renderiza entera.
    """
    images = page.get_images(full=True)
    placements = 0
    for img in images:
        xref, smask = img[0], img[1]
        if smask or doc.xref_get_key(xref, "Mask")[0] != "null" or doc.xref_get_key(xref, "ImageMask")[1] == "true":
            return None
        try:
            placements += len(page.get_image_rects(xref))
        except Exception:
            return None
    if placements != 1:
        return None
    best = None
    best_area = 0.0
    for img in images:
        xref = img[0]
        try:
            rects = page.get_image_rects(xref)
        except Exception:
            continue
        for r in rects:
            area = r.width * r.height
            if area > best_area:
                best_area = area
                best = (xref, r)
    if best is None:
        return None
    xref, rect = best
    page_area = page.rect.width * page.rect.height
    if page_area <= 0 or best_area < 0.9 * page_area:
        return None
    try:
        data = doc.extract_image(xref)["image"]
    except Exception:
        return None
    arr = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if arr is None:
        return None
    ih, iw = arr.shape[:2]
    aspect_img = iw / ih
    aspect_rect = rect.width / rect.height if rect.height else 0
    if aspect_rect <= 0 or abs(aspect_img - aspect_rect) / aspect_img > 0.02:
        return None
    return xref, rect, data, arr


def ensure_min_dpi(img: PageImage, min_dpi: float = 300.0) -> PageImage:
    """Reescala la imagen a al menos ``min_dpi`` para que el OCR trabaje bien.

    Muchos escaneos vienen a 75-150 dpi; el OCR (especialmente en texto
    pequeño como las notas a pie) necesita ~300 dpi. Devuelve un PageImage
    ampliado con sus factores px->pt actualizados.
    """
    if img.img is None or img.dpi >= min_dpi:
        return img
    factor = min_dpi / img.dpi
    h, w = img.img.shape[:2]
    big = cv2.resize(img.img, (int(w * factor), int(h * factor)), interpolation=cv2.INTER_CUBIC)
    return PageImage(
        img=big,
        sx=img.sx / factor,
        sy=img.sy / factor,
        ox=img.ox,
        oy=img.oy,
        dpi=min_dpi,
        source=f"{img.source}+upscaled",
        raw_bytes=img.raw_bytes,
    )


def render_page(doc: pymupdf.Document, index: int, dpi: float = 300.0) -> PageImage:
    """Obtiene la imagen de la página ``index`` (0-based) con su mapeo a puntos."""
    page = doc[index]
    if page.rotation == 0:
        found = _largest_covering_image(doc, page)
        if found is not None:
            _xref, rect, raw, arr = found
            sx = rect.width / arr.shape[1]
            sy = rect.height / arr.shape[0]
            img_dpi = arr.shape[1] / (rect.width / 72.0) if rect.width else dpi
            return PageImage(
                img=arr,
                sx=sx,
                sy=sy,
                ox=rect.x0,
                oy=rect.y0,
                dpi=img_dpi,
                source="embedded",
                raw_bytes=raw,
            )
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csRGB, alpha=False)
    arr = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)
    scale = 72.0 / dpi
    return PageImage(
        img=bgr,
        sx=scale,
        sy=scale,
        ox=0.0,
        oy=0.0,
        dpi=dpi,
        source="rendered",
        raw_bytes=None,
    )
