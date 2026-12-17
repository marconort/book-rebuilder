"""Configuración de trabajos de reconstrucción (compartida CLI/GUI)."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

MODES: dict[str, dict] = {
    "conservative": {
        "min_word_conf": 50.0,
        "page_min_conf": 80.0,
        "page_low_conf_ratio": 0.15,
        "figure_min_area_frac": 0.004,
        "image_quality": 90,
        "keep_dubious_figures": True,
    },
    "balanced": {
        "min_word_conf": 40.0,
        "page_min_conf": 70.0,
        "page_low_conf_ratio": 0.30,
        "figure_min_area_frac": 0.008,
        "image_quality": 80,
        "keep_dubious_figures": True,
    },
    "aggressive": {
        "min_word_conf": 30.0,
        "page_min_conf": 55.0,
        "page_low_conf_ratio": 0.45,
        "figure_min_area_frac": 0.015,
        "image_quality": 65,
        "keep_dubious_figures": False,
    },
}

QUALITY_PRESETS: dict[str, int] = {"low": 55, "medium": 80, "high": 92, "lossless": 100}

DEFAULT_FONT_CHAIN = ["Noto Serif", "Liberation Serif", "EB Garamond", "DejaVu Serif"]

FONT_AUTO_MODES = ("off", "document", "page")


def parse_page_range(spec: str) -> set[int]:
    """Convierte una especificación estilo impresora ("1,3-5,10-20") en páginas 1-based."""
    pages: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            start_s, end_s = part.split("-", 1)
            start, end = int(start_s), int(end_s)
            if start > end:
                raise ValueError(f"Rango inválido: {part!r} (inicio > fin)")
            pages.update(range(start, end + 1))
        else:
            pages.add(int(part))
    if not pages:
        raise ValueError(f"Especificación de páginas vacía: {spec!r}")
    return pages


def format_page_set(pages: set[int]) -> str:
    """Formatea un conjunto de páginas como cadena compacta ("1-3,5,7-9")."""
    if not pages:
        return ""
    out: list[str] = []
    sorted_pages = sorted(pages)
    start = prev = sorted_pages[0]
    for p in sorted_pages[1:]:
        if p == prev + 1:
            prev = p
        else:
            out.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = p
    out.append(f"{start}-{prev}" if start != prev else str(start))
    return ",".join(out)


@dataclass
class JobConfig:
    """Parámetros de un trabajo de reconstrucción.

    Los valores ``None`` significan "usar el preset del modo elegido".
    """

    input_path: Path
    output_path: Path | None = None
    language: str = "spa"
    engine: str = "auto"
    font: str | None = None
    font_headings: str | None = None
    font_auto: str = "document"
    font_candidates: tuple[str, ...] = ()
    mode: str = "balanced"
    quality: str = "medium"
    pages: set[int] | None = None
    dpi: int = 300
    ocr_dpi: int = 300
    placement: str = "line"
    keep_figures: bool = True
    min_word_conf: float | None = None
    page_min_conf: float | None = None
    page_low_conf_ratio: float | None = None
    figure_min_area_frac: float | None = None
    image_quality: int | None = None
    keep_dubious_figures: bool | None = None
    out_min_token_ratio: float = 0.80
    out_max_styled_words: int = 20
    workers: int = 0
    preview: bool = False
    preview_pages: int = 5
    reuse_ocr_layer: str = "auto"
    ocr_layer_min_quality: float = 0.80
    extra_font_dirs: tuple[Path, ...] = ()
    meta_title: str | None = None
    meta_author: str | None = None
    meta_subject: str | None = None
    meta_keywords: str | None = None
    overwrite: bool = False
    keep_temp: bool = False

    def resolved(self) -> JobConfig:
        """Devuelve una copia con los presets del modo aplicados a los campos ``None``."""
        if self.mode not in MODES:
            raise ValueError(f"Modo desconocido: {self.mode!r} (valores: {', '.join(MODES)})")
        preset = MODES[self.mode]
        qc = QUALITY_PRESETS.get(self.quality)
        if qc is None:
            raise ValueError(f"Calidad desconocida: {self.quality!r} (valores: {', '.join(QUALITY_PRESETS)})")
        cfg = JobConfig(**{f.name: getattr(self, f.name) for f in fields(self)})
        if cfg.min_word_conf is None:
            cfg.min_word_conf = preset["min_word_conf"]
        if cfg.page_min_conf is None:
            cfg.page_min_conf = preset["page_min_conf"]
        if cfg.page_low_conf_ratio is None:
            cfg.page_low_conf_ratio = preset["page_low_conf_ratio"]
        if cfg.figure_min_area_frac is None:
            cfg.figure_min_area_frac = preset["figure_min_area_frac"]
        if cfg.image_quality is None:
            cfg.image_quality = qc if self.image_quality is None else preset["image_quality"]
        if cfg.keep_dubious_figures is None:
            cfg.keep_dubious_figures = preset["keep_dubious_figures"]
        if cfg.output_path is None:
            cfg.output_path = self.input_path.with_name(f"{self.input_path.stem}-reconstruido.pdf")
        if cfg.workers <= 0:
            cfg.workers = min(16, os.cpu_count() or 4)
        if cfg.ocr_dpi <= 0:
            cfg.ocr_dpi = 300
        if cfg.font_auto not in FONT_AUTO_MODES:
            raise ValueError(f"font_auto desconocido: {cfg.font_auto!r} (valores: {', '.join(FONT_AUTO_MODES)})")
        if isinstance(cfg.font_candidates, str):
            cfg.font_candidates = tuple(f.strip() for f in cfg.font_candidates.split(",") if f.strip())
        if cfg.reuse_ocr_layer not in ("auto", "always", "never"):
            raise ValueError(f"reuse_ocr_layer desconocido: {cfg.reuse_ocr_layer!r} (valores: auto, always, never)")
        return cfg

    @classmethod
    def from_toml(cls, path: Path, **overrides) -> JobConfig:
        """Carga configuración desde un archivo TOML (sección [job]) con overrides del CLI."""
        data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        job = dict(data.get("job", {}))
        if "pages" in job and isinstance(job["pages"], str):
            job["pages"] = parse_page_range(job["pages"])
        for key, value in overrides.items():
            if value is not None:
                job[key] = value
        if "input_path" not in job:
            raise ValueError(f"El archivo de configuración {path} no define job.input_path")
        job["input_path"] = Path(job["input_path"])
        if "output_path" in job:
            job["output_path"] = Path(job["output_path"])
        if "font_candidates" in job and isinstance(job["font_candidates"], list):
            job["font_candidates"] = tuple(job["font_candidates"])
        if "extra_font_dirs" in job:
            job["extra_font_dirs"] = tuple(Path(p) for p in job["extra_font_dirs"])
        return cls(**job)
