"""Limpieza de la imagen escaneada: deskew, blanqueado de fondo, denoise.

La versión limpia en escala de grises alimenta al OCR; la máscara binaria de
tinta alimenta la detección de figuras. Todo el código es una implementación
propia (inspirada en técnicas habituales de proyección y filtrado adaptativo).
"""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class CleanedPage:
    """Imagen de página ya limpiada."""

    gray: np.ndarray
    color: np.ndarray
    binary: np.ndarray
    angle: float


def to_gray(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return img
    if img.shape[2] == 4:
        img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def to_color(img: np.ndarray) -> np.ndarray:
    if img.ndim == 2:
        return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:
        return cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)
    return img


def estimate_skew(gray: np.ndarray, max_angle: float = 8.0) -> float:
    """Estima el ángulo de inclinación por maximización de la varianza del
    perfil de proyección horizontal sobre una versión reducida y binarizada."""
    h, w = gray.shape
    scale = 800.0 / max(h, w)
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA) if scale < 1 else gray
    binary = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    sh, sw = binary.shape
    center = (sw / 2, sh / 2)

    def score_at(angle: float) -> float:
        m = cv2.getRotationMatrix2D(center, angle, 1.0)
        rot = cv2.warpAffine(binary, m, (sw, sh), flags=cv2.INTER_NEAREST, borderValue=0)
        profile = rot.sum(axis=1, dtype=np.float64)
        return float(np.var(profile))

    coarse = max(score_at(a) for a in np.arange(-max_angle, max_angle + 0.5, 0.5))
    best = max(np.arange(-max_angle, max_angle + 0.5, 0.5), key=score_at)
    fine_lo, fine_hi = best - 0.5, best + 0.5
    best_fine = max(np.arange(fine_lo, fine_hi + 0.05, 0.05), key=score_at)
    _ = coarse
    return float(best_fine)


def _rotate(img: np.ndarray, angle: float, border_value) -> np.ndarray:
    if abs(angle) < 0.05:
        return img
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(
        img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_CONSTANT, borderValue=border_value
    )


def whiten_background(gray: np.ndarray) -> np.ndarray:
    """Aplana el fondo del papel (tinte amarillento, sombras del lomo) dividiendo
    la imagen por su fondo estimado con una mediana grande (flat-field).

    La división conserva la intensidad relativa de los trazos (un trazo claro no
    se aplasta), mientras que la versión anterior por sustracción+normalización
    podía perder trazos finos en papel muy tintado. A/B medido sobre el Klein
    (86 dpi, papel tintado) y el Naomi (papel limpio): la división recupera +2
    líneas de texto en el índice del Klein y +1,4 de confianza media sin
    empeorar nada en el Naomi. El kernel grande (≥ altura de página/40) no se
    come el texto: solo estima el fondo.
    """
    k = max(15, (min(gray.shape) // 40) | 1)
    bg = cv2.medianBlur(gray, k)
    return cv2.divide(gray, bg, scale=255)


def clean_image(img: np.ndarray, deskew: bool = True) -> CleanedPage:
    """Limpia una imagen de página (BGR o gris) para OCR y detección de figuras.

    Todo (gray para OCR, color para figuras/fallback, binary para filetes y
    estilos) queda en el MISMO marco deskew: así el texto reconstruido sale recto
    y con los márgenes del libro, no con la inclinación del escaneo.
    """
    gray0 = to_gray(img)
    color0 = to_color(img)
    angle = estimate_skew(gray0) if deskew else 0.0
    gray = _rotate(gray0, angle, border_value=255)
    color = _rotate(color0, angle, border_value=(255, 255, 255))

    white = whiten_background(gray)
    white = cv2.medianBlur(white, 3)
    blur = cv2.GaussianBlur(white, (0, 0), 1.0)
    sharp = cv2.addWeighted(white, 1.5, blur, -0.5, 0)
    binary = cv2.adaptiveThreshold(sharp, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY_INV, 31, 15)
    return CleanedPage(gray=sharp, color=color, binary=binary, angle=angle)


def clean_figure_crop(bgr: np.ndarray) -> np.ndarray:
    """Limpia un recorte gráfico: aclara el fondo y reduce speckle preservando bordes."""
    gray = to_gray(bgr)
    if min(gray.shape[:2]) < 25:
        return gray
    gray = whiten_background(gray)
    gray = cv2.fastNlMeansDenoising(gray, None, h=12, templateWindowSize=7, searchWindowSize=21)
    return np.where(gray > 200, 255, gray).astype(np.uint8)
