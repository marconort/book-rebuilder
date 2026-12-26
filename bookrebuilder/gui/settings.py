"""Panel de ajustes de la GUI: construye el MISMO ``JobConfig`` que la CLI."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QLineEdit,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..core.config import FONT_AUTO_MODES, MODES, QUALITY_PRESETS, JobConfig, parse_page_range
from ..core.fonts import list_families
from ..core.ocr import engine_available

AUTO_FONT = "(automática por métrica)"
SAME_AS_BODY = "(como el cuerpo / automática)"

_ENGINES = ("auto", "tesseract", "rapidocr", "paddle", "ocrmypdf")
_FONT_AUTO_LABELS = {
    "document": "una familia para todo el libro",
    "page": "por página si difiere claramente",
    "off": "desactivada (cadena por defecto)",
}
_LANGS = ("spa", "eng", "spa+eng", "fra", "deu", "ita", "por", "cat")


def _combo(items, current: str | None = None, editable: bool = False) -> QComboBox:
    box = QComboBox()
    box.setEditable(editable)
    for it in items:
        box.addItem(it)
    if current is not None:
        box.setCurrentText(current)
    return box


def _preset_spin(lo: float, hi: float, step: float, decimals: int = 1) -> QDoubleSpinBox:
    """Spin con valor especial «según modo» (= None en JobConfig)."""
    spin = QDoubleSpinBox()
    spin.setRange(lo - step, hi)
    spin.setSingleStep(step)
    spin.setDecimals(decimals)
    spin.setSpecialValueText("según modo")
    spin.setValue(lo - step)
    return spin


class SettingsPanel(QWidget):
    """Ajustes de idioma, motor, tipografía, modo, calidad, ilustraciones y umbrales."""

    def __init__(self):
        super().__init__()
        families = list_families()

        self.language = _combo(_LANGS, "spa", editable=True)
        engines = [e for e in _ENGINES if e == "auto" or engine_available(e)]
        self.engine = _combo(engines, "auto")
        self.reuse_layer = _combo(("auto", "always", "never"), "auto")
        self.ocr_dpi = QSpinBox()
        self.ocr_dpi.setRange(150, 600)
        self.ocr_dpi.setSingleStep(25)
        self.ocr_dpi.setValue(300)

        self.font = _combo([AUTO_FONT, *families], AUTO_FONT, editable=True)
        self.font_headings = _combo([SAME_AS_BODY, *families], SAME_AS_BODY, editable=True)
        self.font_auto = QComboBox()
        for key in FONT_AUTO_MODES:
            self.font_auto.addItem(_FONT_AUTO_LABELS[key], key)
        self.font_auto.setCurrentIndex(list(FONT_AUTO_MODES).index("document"))

        self.mode = _combo(list(MODES), "balanced")
        self.quality = _combo(list(QUALITY_PRESETS), "medium")
        self.placement = _combo(("line", "word", "block"), "line")
        self.pages = QLineEdit()
        self.pages.setPlaceholderText("todas (p. ej. 1-20,35)")
        self.keep_figures = QCheckBox("Conservar ilustraciones")
        self.keep_figures.setChecked(True)
        self.keep_dubious = QCheckBox("Conservar también regiones dudosas")
        self.keep_dubious.setTristate(True)
        self.keep_dubious.setCheckState(Qt.CheckState.PartiallyChecked)
        self.keep_dubious.setToolTip("Parcial = según el modo elegido")
        self.workers = QSpinBox()
        self.workers.setRange(0, 64)
        self.workers.setSpecialValueText(f"automático ({min(16, os.cpu_count() or 4)})")

        self.min_conf = _preset_spin(0, 100, 5)
        self.page_min_conf = _preset_spin(0, 100, 5)
        self.layer_quality = QDoubleSpinBox()
        self.layer_quality.setRange(0.0, 1.0)
        self.layer_quality.setSingleStep(0.05)
        self.layer_quality.setValue(0.80)

        self.meta_title = QLineEdit()
        self.meta_title.setPlaceholderText("Título del ejemplar…")
        self.meta_author = QLineEdit()
        self.meta_author.setPlaceholderText("Autor(es)…")
        self.meta_subject = QLineEdit()
        self.meta_subject.setPlaceholderText("Tema; convención: editorial, año (p. ej. 'Paidós, 2007')")
        self.meta_keywords = QLineEdit()
        self.meta_keywords.setPlaceholderText("Palabras clave separadas por comas…")

        ocr_box = QGroupBox("OCR")
        f = QFormLayout(ocr_box)
        f.addRow("Idioma", self.language)
        f.addRow("Motor", self.engine)
        f.addRow("Capa OCR existente", self.reuse_layer)
        f.addRow("DPI de OCR", self.ocr_dpi)
        f.addRow("Hilos", self.workers)

        font_box = QGroupBox("Tipografía")
        f = QFormLayout(font_box)
        f.addRow("Fuente del cuerpo", self.font)
        f.addRow("Fuente de títulos", self.font_headings)
        f.addRow("Elección por métrica", self.font_auto)

        rb_box = QGroupBox("Reconstrucción")
        f = QFormLayout(rb_box)
        f.addRow("Modo", self.mode)
        f.addRow("Calidad de imágenes", self.quality)
        f.addRow("Colocación", self.placement)
        f.addRow("Páginas", self.pages)
        f.addRow(self.keep_figures)
        f.addRow(self.keep_dubious)

        meta_box = QGroupBox("Metadatos del ejemplar")
        f = QFormLayout(meta_box)
        f.addRow("Título", self.meta_title)
        f.addRow("Autor", self.meta_author)
        f.addRow("Tema (editorial, año)", self.meta_subject)
        f.addRow("Palabras clave", self.meta_keywords)

        th_box = QGroupBox("Umbrales de calidad")
        f = QFormLayout(th_box)
        f.addRow("Confianza mínima por palabra", self.min_conf)
        f.addRow("Confianza media mínima por página", self.page_min_conf)
        f.addRow("Calidad mínima de capa OCR", self.layer_quality)

        lay = QVBoxLayout(self)
        for box in (ocr_box, font_box, rb_box, meta_box, th_box):
            lay.addWidget(box)
        lay.addStretch(1)
        self.keep_figures.toggled.connect(self.keep_dubious.setEnabled)

    def to_config(self, input_path: Path, output_path: Path | None) -> JobConfig:
        """JobConfig equivalente a la línea de comandos; lanza ValueError si un
        campo no es válido (p. ej. el rango de páginas)."""
        font = self.font.currentText().strip()
        headings = self.font_headings.currentText().strip()
        pages_spec = self.pages.text().strip()
        keep_dubious = {
            Qt.CheckState.Checked: True,
            Qt.CheckState.Unchecked: False,
        }.get(self.keep_dubious.checkState())
        min_conf = self.min_conf.value()
        page_min = self.page_min_conf.value()
        return JobConfig(
            input_path=Path(input_path),
            output_path=Path(output_path) if output_path else None,
            language=self.language.currentText().strip() or "spa",
            engine=self.engine.currentText(),
            font=None if font in ("", AUTO_FONT) else font,
            font_headings=None if headings in ("", SAME_AS_BODY) else headings,
            font_auto=self.font_auto.currentData(),
            mode=self.mode.currentText(),
            quality=self.quality.currentText(),
            pages=parse_page_range(pages_spec) if pages_spec else None,
            ocr_dpi=self.ocr_dpi.value(),
            placement=self.placement.currentText(),
            keep_figures=self.keep_figures.isChecked(),
            keep_dubious_figures=keep_dubious,
            min_word_conf=None if min_conf < 0 else min_conf,
            page_min_conf=None if page_min < 0 else page_min,
            reuse_ocr_layer=self.reuse_layer.currentText(),
            ocr_layer_min_quality=self.layer_quality.value(),
            workers=self.workers.value(),
            overwrite=True,
            meta_title=self.meta_title.text().strip() or None,
            meta_author=self.meta_author.text().strip() or None,
            meta_subject=self.meta_subject.text().strip() or None,
            meta_keywords=self.meta_keywords.text().strip() or None,
        )
