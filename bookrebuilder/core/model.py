"""Modelo de datos compartido por todas las etapas del pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

BBox = tuple[float, float, float, float]


@dataclass
class RawWord:
    """Una palabra reconocida por el OCR, en píxeles de la imagen de página."""

    text: str
    x0: int
    y0: int
    x1: int
    y1: int
    conf: float
    block_hint: int = 0
    line_hint: int = 0
    bold: bool = False
    italic: bool = False
    low_conf: bool = False
    slant: float | None = None  # inclinación medida sobre la tinta (evidencia de cursiva)

    @property
    def w(self) -> int:
        return self.x1 - self.x0

    @property
    def h(self) -> int:
        return self.y1 - self.y0

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


@dataclass
class OcrPage:
    """Salida normalizada de cualquier motor OCR."""

    words: list[RawWord]
    img_w: int
    img_h: int
    engine: str = ""

    @property
    def mean_conf(self) -> float:
        return sum(w.conf for w in self.words) / len(self.words) if self.words else 0.0


@dataclass
class Line:
    """Línea de texto agrupada geométricamente (píxeles)."""

    words: list[RawWord]
    bbox: BBox
    font_px: float = 0.0
    baseline_px: float = 0.0
    bold: bool = False
    italic: bool = False
    kind: str = "body"
    needs_refine: bool = False
    leader: object | None = None  # leaders.LeaderRun: guía de puntos de índice (D14)

    @property
    def text(self) -> str:
        return " ".join(w.text for w in self.words)


@dataclass
class Block:
    """Bloque/Columna: conjunto de líneas con solapamiento horizontal."""

    lines: list[Line] = field(default_factory=list)
    bbox: BBox = (0, 0, 0, 0)
    bold: bool = False

    @property
    def text(self) -> str:
        return "\n".join(ln.text for ln in self.lines)


@dataclass
class PageLayout:
    """Jerarquía línea/bloque de una página, en píxeles de la imagen."""

    blocks: list[Block]
    img_w: int
    img_h: int
    body_font_px: float = 0.0
    rules: list[Line] = field(default_factory=list)


@dataclass
class FigureRegion:
    """Región gráfica detectada (ilustración, foto, diagrama), en píxeles."""

    bbox: BBox
    kind: str = "lineart"
    dubious: bool = False


@dataclass
class PageInfo:
    """Análisis de una página del PDF de entrada (Módulo 1)."""

    index: int
    width_pt: float
    height_pt: float
    rotation: int
    has_digital_text: bool
    is_blank: bool
    color_mode: str
    image_dpi: float | None
    image_covers_page: bool
    ink_fraction: float
    dark_ink_fraction: float = 0.0
    has_ocr_layer: bool = False


@dataclass
class PageResult:
    """Resultado del procesamiento de una página."""

    index: int
    action: str
    words: int = 0
    mean_conf: float = 0.0
    low_conf_ratio: float = 0.0
    figures: int = 0
    lines: int = 0
    notes: list[str] = field(default_factory=list)

    @property
    def needs_review(self) -> bool:
        return any(n.startswith("REVISAR") for n in self.notes)


@dataclass
class Report:
    """Informe final de un trabajo."""

    src: Path
    dst: Path
    pages_total: int = 0
    pages_rebuilt: int = 0
    pages_copied: int = 0
    pages_image_fallback: int = 0
    pages_blank: int = 0
    pages_failed: list[int] = field(default_factory=list)
    words_total: int = 0
    figures_kept: int = 0
    mean_conf: float = 0.0
    review_pages: list[int] = field(default_factory=list)
    page_results: list[PageResult] = field(default_factory=list)
    src_bytes: int = 0
    dst_bytes: int = 0
    duration_s: float = 0.0
    font_notes: list[str] = field(default_factory=list)
    meta_notes: list[str] = field(default_factory=list)

    @property
    def reduction_pct(self) -> float:
        if self.src_bytes <= 0:
            return 0.0
        return (1.0 - self.dst_bytes / self.src_bytes) * 100.0

    def to_text(self) -> str:
        lines = [
            "Informe de reconstrucción",
            f"  Origen:            {self.src} ({self.src_bytes / 1e6:.2f} MB)",
            f"  Salida:            {self.dst} ({self.dst_bytes / 1e6:.2f} MB)",
            f"  Reducción:         {self.reduction_pct:.1f} %",
            f"  Páginas totales:   {self.pages_total}",
            f"    reconstruidas:   {self.pages_rebuilt}",
            f"    copiadas:        {self.pages_copied}",
            f"    imagen (fallback): {self.pages_image_fallback}",
            f"    en blanco:       {self.pages_blank}",
            f"    fallidas:        {len(self.pages_failed)} {self.pages_failed or ''}",
            f"  Palabras OCR:      {self.words_total} (confianza media {self.mean_conf:.1f})",
            f"  Ilustraciones:     {self.figures_kept}",
            f"  Páginas a revisar: {self.review_pages or 'ninguna'}",
            f"  Tiempo:            {self.duration_s:.1f} s",
        ]
        if self.font_notes:
            lines.append("  Tipografía:")
            lines.extend(f"    - {n}" for n in self.font_notes)
        if self.meta_notes:
            lines.append("  Metadatos:")
            lines.extend(f"    - {n}" for n in self.meta_notes)
        return "\n".join(lines)

    def detail_text(self) -> str:
        """Informe + notas por página (contenido del sidecar ``.informe.txt``)."""
        lines = [self.to_text(), "", "Notas por página:"]
        for r in self.page_results:
            if r.notes:
                lines.append(f"  p{r.index + 1} [{r.action}]: " + " | ".join(r.notes))
        return "\n".join(lines)
