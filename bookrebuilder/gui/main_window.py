"""Ventana principal de BookRebuilder (Fase 4)."""

from __future__ import annotations

import tempfile
from pathlib import Path

import pymupdf
from PySide6.QtCore import QObject, QRunnable, QSettings, Qt, QThread, QThreadPool, QUrl, Signal, Slot
from PySide6.QtGui import QAction, QBrush, QColor, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..core.model import PageInfo, Report
from ..core.pdf_analyzer import analyze_document
from ..core.progress import EtaEstimator, format_seconds
from .preview import ComparisonView
from .settings import SettingsPanel
from .worker import JobWorker

PHASES = [
    ("muestreo", "Muestreo y fuente"),
    ("análisis", "Análisis"),
    ("ocr", "OCR"),
    ("reconstrucción", "Reconstrucción"),
    ("guardado", "Guardado"),
]
_ACTION_LABELS = {
    "rebuilt": "reconstruida",
    "image_fallback": "imagen (fallback)",
    "copied_text": "copiada (texto digital)",
    "copied_range": "copiada (fuera de rango)",
    "blank": "en blanco",
}


def default_output_for(path: Path) -> Path:
    return path.with_name(f"{path.stem}-reconstruido.pdf")


def describe_original(path: Path, infos: list[PageInfo]) -> str:
    """Resumen legible del PDF de entrada (para el panel «Original»)."""
    n = len(infos)
    size_mb = path.stat().st_size / 1e6
    lines = [f"<b>{path.name}</b>", f"{n} página(s), {size_mb:.2f} MB"]
    if infos:
        first = infos[0]
        lines.append(
            f"Tamaño de página: {first.width_pt:.0f} × {first.height_pt:.0f} pt "
            f"({first.width_pt / 72 * 25.4:.0f} × {first.height_pt / 72 * 25.4:.0f} mm)"
        )
        dpis = sorted(i.image_dpi for i in infos if i.image_dpi)
        if dpis:
            lines.append(f"Resolución de escaneo: ~{dpis[len(dpis) // 2]:.0f} dpi")
        colors: dict[str, int] = {}
        for i in infos:
            colors[i.color_mode] = colors.get(i.color_mode, 0) + 1
        lines.append("Color: " + ", ".join(f"{k} {v}" for k, v in sorted(colors.items())))
        digital = sum(1 for i in infos if i.has_digital_text)
        layer = sum(1 for i in infos if i.has_ocr_layer)
        blank = sum(1 for i in infos if i.is_blank)
        lines.append(f"Con texto digital (se copian): {digital}")
        lines.append(f"Con capa OCR invisible: {layer}")
        lines.append(f"En blanco: {blank}")
        lines.append(f"A reconstruir: {n - digital - blank}")
    return "<br>".join(lines)


class _AnalyzeSignals(QObject):
    done = Signal(object, object)
    failed = Signal(object, str)


class _AnalyzeTask(QRunnable):
    """Analiza el PDF de entrada fuera del hilo de la interfaz."""

    def __init__(self, path: Path):
        super().__init__()
        self.path = path
        self.signals = _AnalyzeSignals()

    def run(self) -> None:
        try:
            with pymupdf.open(self.path) as doc:
                infos = analyze_document(doc)
        except Exception as exc:
            self.signals.failed.emit(self.path, f"{type(exc).__name__}: {exc}")
            return
        self.signals.done.emit(self.path, infos)


class MainWindow(QMainWindow):
    """Arrastrar y soltar, ajustes, vista previa comparativa, progreso e informe."""

    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"BookRebuilder {__version__}")
        self.resize(1400, 900)
        self.setAcceptDrops(True)
        self.settings_store = QSettings("BookRebuilder", "BookRebuilder")

        self.input_path: Path | None = None
        self.infos: list[PageInfo] = []
        self.report: Report | None = None
        self._thread: QThread | None = None
        self._worker: JobWorker | None = None
        self._job_kind = ""
        self._eta = EtaEstimator()
        self._tmpdir = tempfile.TemporaryDirectory(prefix="bookrebuilder-gui-")

        self.input_edit = QLineEdit()
        self.input_edit.setReadOnly(True)
        self.input_edit.setPlaceholderText("Arrastra aquí un PDF escaneado…")
        self.open_btn = QPushButton("Abrir…")
        self.output_edit = QLineEdit()
        self.output_edit.setPlaceholderText("PDF de salida")
        self.output_btn = QPushButton("Guardar como…")
        top = QHBoxLayout()
        top.addWidget(QLabel("Original:"))
        top.addWidget(self.input_edit, 3)
        top.addWidget(self.open_btn)
        top.addSpacing(16)
        top.addWidget(QLabel("Salida:"))
        top.addWidget(self.output_edit, 3)
        top.addWidget(self.output_btn)

        self.settings = SettingsPanel()
        self.info_label = QLabel("Ningún archivo cargado.")
        self.info_label.setWordWrap(True)
        self.info_label.setTextFormat(Qt.TextFormat.RichText)
        info_box = QGroupBox("Original")
        QVBoxLayout(info_box).addWidget(self.info_label)
        left = QWidget()
        left_lay = QVBoxLayout(left)
        left_lay.addWidget(info_box)
        left_lay.addWidget(self.settings)
        scroll = QScrollArea()
        scroll.setWidget(left)
        scroll.setWidgetResizable(True)
        scroll.setMinimumWidth(340)

        self.compare = ComparisonView()
        self.report_text = QPlainTextEdit()
        self.report_text.setReadOnly(True)
        self.page_table = QTableWidget(0, 5)
        self.page_table.setHorizontalHeaderLabels(["Página", "Acción", "Palabras", "Confianza", "Notas"])
        self.page_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.page_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.page_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.page_table.verticalHeader().setVisible(False)
        report_tab = QSplitter(Qt.Orientation.Vertical)
        report_tab.addWidget(self.report_text)
        report_tab.addWidget(self.page_table)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.compare, "Comparación original | reconstruido")
        self.tabs.addTab(report_tab, "Informe")
        for w in (self.input_edit, self.output_edit, self.report_text, self.page_table):
            w.setAcceptDrops(False)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(scroll)
        split.addWidget(self.tabs)
        split.setStretchFactor(1, 1)
        split.setSizes([380, 1020])

        self.phase_labels: dict[str, QLabel] = {}
        phases_row = QHBoxLayout()
        for key, label in PHASES:
            lbl = QLabel(label)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.phase_labels[key] = lbl
            phases_row.addWidget(lbl)
        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress_msg = QLabel("Listo.")
        self.time_label = QLabel("")
        self.test_btn = QPushButton("Probar página actual")
        self.test_btn.setToolTip("Reconstruye solo la página visible en un temporal y la muestra a la derecha")
        self.run_btn = QPushButton("Reconstruir")
        self.run_btn.setDefault(True)
        self.cancel_btn = QPushButton("Cancelar")
        self.open_out_btn = QPushButton("Abrir salida")
        self.save_report_btn = QPushButton("Guardar informe…")
        buttons = QHBoxLayout()
        buttons.addWidget(self.progress_msg, 1)
        buttons.addWidget(self.time_label)
        for b in (self.test_btn, self.run_btn, self.cancel_btn, self.open_out_btn, self.save_report_btn):
            buttons.addWidget(b)

        central = QWidget()
        root = QVBoxLayout(central)
        root.addLayout(top)
        root.addWidget(split, 1)
        root.addLayout(phases_row)
        root.addWidget(self.progress)
        root.addLayout(buttons)
        self.setCentralWidget(central)

        open_act = QAction("Abrir…", self)
        open_act.setShortcut(QKeySequence.StandardKey.Open)
        open_act.triggered.connect(self.choose_input)
        quit_act = QAction("Salir", self)
        quit_act.setShortcut(QKeySequence.StandardKey.Quit)
        quit_act.triggered.connect(self.close)
        menu = self.menuBar().addMenu("&Archivo")
        menu.addAction(open_act)
        menu.addSeparator()
        menu.addAction(quit_act)

        self.open_btn.clicked.connect(self.choose_input)
        self.output_btn.clicked.connect(self.choose_output)
        self.run_btn.clicked.connect(self.run_full)
        self.test_btn.clicked.connect(self.run_current_page)
        self.cancel_btn.clicked.connect(self.cancel_job)
        self.open_out_btn.clicked.connect(self.open_output)
        self.save_report_btn.clicked.connect(self.save_report)
        self.page_table.cellDoubleClicked.connect(self._on_table_double_click)
        self._set_phase(None)
        self._update_buttons()

    def dragEnterEvent(self, event):  # noqa: N802 (API de Qt)
        urls = event.mimeData().urls()
        if urls and any(u.toLocalFile().lower().endswith(".pdf") for u in urls):
            event.acceptProposedAction()

    def dropEvent(self, event):  # noqa: N802 (API de Qt)
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.suffix.lower() == ".pdf" and path.is_file():
                self.load_input(path)
                event.acceptProposedAction()
                return

    def choose_input(self) -> None:
        start = str(self.settings_store.value("last_dir", str(Path.home())))
        name, _ = QFileDialog.getOpenFileName(self, "Abrir PDF escaneado", start, "PDF (*.pdf)")
        if name:
            self.load_input(Path(name))

    def choose_output(self) -> None:
        start = self.output_edit.text() or str(Path.home())
        name, _ = QFileDialog.getSaveFileName(self, "PDF de salida", start, "PDF (*.pdf)")
        if name:
            if not name.lower().endswith(".pdf"):
                name += ".pdf"
            self.output_edit.setText(name)

    def load_input(self, path: Path) -> None:
        """Carga un PDF: vista previa del original inmediata y análisis en segundo plano."""
        if self._thread is not None:
            return
        path = path.resolve()
        self.input_path = path
        self.report = None
        self.infos = []
        self.settings_store.setValue("last_dir", str(path.parent))
        self.input_edit.setText(str(path))
        self.output_edit.setText(str(default_output_for(path)))
        self.report_text.clear()
        self.page_table.setRowCount(0)
        try:
            with pymupdf.open(path) as doc:
                n = doc.page_count
        except Exception as exc:
            QMessageBox.critical(self, "BookRebuilder", f"No se puede abrir {path.name}:\n{exc}")
            self.input_path = None
            self._update_buttons()
            return
        self.compare.set_original(path, n)
        self.info_label.setText(f"<b>{path.name}</b><br>{n} página(s) — analizando…")
        task = _AnalyzeTask(path)
        task.signals.done.connect(self._on_analyzed)
        task.signals.failed.connect(lambda p, msg: self.info_label.setText(f"Error al analizar: {msg}"))
        QThreadPool.globalInstance().start(task)
        self._update_buttons()
        self.tabs.setCurrentIndex(0)

    @Slot(object, object)
    def _on_analyzed(self, path: Path, infos: list[PageInfo]) -> None:
        if path != self.input_path:
            return
        self.infos = infos
        self.info_label.setText(describe_original(path, infos))

    def _output_path(self) -> Path | None:
        text = self.output_edit.text().strip()
        return Path(text).expanduser().resolve() if text else None

    def run_full(self) -> None:
        if self.input_path is None or self._thread is not None:
            return
        out = self._output_path()
        if out is None:
            QMessageBox.warning(self, "BookRebuilder", "Indica un PDF de salida.")
            return
        if out == self.input_path:
            QMessageBox.warning(self, "BookRebuilder", "La salida debe ser distinta del original (nunca se modifica).")
            return
        if out.exists():
            ans = QMessageBox.question(self, "BookRebuilder", f"{out.name} ya existe. ¿Reemplazarlo?")
            if ans != QMessageBox.StandardButton.Yes:
                return
        self._start(out, pages=None, kind="full")

    def run_current_page(self) -> None:
        if self.input_path is None or self._thread is not None:
            return
        page_no = self.compare.page_index + 1
        out = Path(self._tmpdir.name) / f"prueba-p{page_no}.pdf"
        self._start(out, pages={page_no}, kind="page")

    def _start(self, out: Path, pages: set[int] | None, kind: str) -> None:
        try:
            cfg = self.settings.to_config(self.input_path, out)
        except ValueError as exc:
            QMessageBox.warning(self, "BookRebuilder", f"Ajuste no válido: {exc}")
            return
        if pages is not None:
            cfg.pages = pages
        self._job_kind = kind
        self._eta.reset()
        self.progress.setValue(0)
        self.progress_msg.setText("Preparando…")
        self.time_label.setText("")
        self._worker = JobWorker(cfg, tag=kind)
        self._thread = QThread(self)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.failed.connect(self._on_failed)
        self._worker.cancelled.connect(self._on_cancelled)
        for sig in (self._worker.finished, self._worker.failed, self._worker.cancelled):
            sig.connect(self._thread.quit)
        self._thread.finished.connect(self._cleanup_thread)
        self._thread.start()
        self._update_buttons()

    def cancel_job(self) -> None:
        if self._worker is not None:
            self._worker.cancel()
            self.progress_msg.setText("Cancelando (al terminar la página en curso)…")
            self.cancel_btn.setEnabled(False)

    @Slot(str, int, int, str)
    def _on_progress(self, phase: str, current: int, total: int, message: str) -> None:
        self._set_phase(phase)
        if total > 0:
            done = current + 1 if phase == "análisis" else current
            self.progress.setValue(int(100 * min(done, total) / total))
            if phase in ("reconstrucción", "análisis", "guardado"):
                elapsed, eta = self._eta.update(min(done, total), total)
                eta_txt = f" — quedan ~{format_seconds(eta)}" if eta > 0 else ""
                self.time_label.setText(f"{format_seconds(elapsed)}{eta_txt}")
        self.progress_msg.setText(message)

    @Slot(object)
    def _on_finished(self, report: Report) -> None:
        self._set_phase(None)
        self.progress.setValue(100)
        if self._job_kind == "page":
            idx = self.compare.page_index
            self.compare.set_rebuilt(report.dst, f"reconstruido (prueba de la página {idx + 1})")
            notes = next((r.notes for r in report.page_results if r.index == idx), [])
            self.progress_msg.setText(
                f"Prueba de la página {idx + 1} lista" + (": " + " | ".join(notes) if notes else ".")
            )
            self.report_text.setPlainText(report.detail_text())
            return
        self.report = report
        self.compare.set_rebuilt(report.dst, "reconstruido")
        try:
            sidecar = report.dst.with_name(report.dst.stem + ".informe.txt")
            sidecar.write_text(report.detail_text(), encoding="utf-8")
        except OSError:
            pass
        self.show_report(report)
        review = len(report.review_pages)
        self.progress_msg.setText(
            f"Hecho: {report.pages_rebuilt}/{report.pages_total} reconstruidas, "
            f"{report.reduction_pct:.1f} % de reducción" + (f", {review} página(s) a revisar" if review else "")
        )

    def show_report(self, report: Report) -> None:
        self.report_text.setPlainText(report.detail_text())
        self.page_table.setRowCount(len(report.page_results))
        review_brush = QBrush(QColor(255, 236, 179))
        for row, r in enumerate(report.page_results):
            cells = [
                str(r.index + 1),
                _ACTION_LABELS.get(r.action, r.action),
                str(r.words) if r.words else "",
                f"{r.mean_conf:.1f}" if r.words else "",
                " | ".join(r.notes),
            ]
            for col, text in enumerate(cells):
                item = QTableWidgetItem(text)
                if col == 0:
                    item.setData(Qt.ItemDataRole.UserRole, r.index)
                if r.needs_review:
                    item.setBackground(review_brush)
                self.page_table.setItem(row, col, item)
        if report.review_pages:
            self.tabs.setCurrentIndex(1)

    def _on_table_double_click(self, row: int, _col: int) -> None:
        item = self.page_table.item(row, 0)
        if item is None:
            return
        self.compare.go_to(int(item.data(Qt.ItemDataRole.UserRole)))
        self.tabs.setCurrentIndex(0)

    @Slot(str)
    def _on_failed(self, message: str) -> None:
        self._set_phase(None)
        self.progress_msg.setText("Error.")
        QMessageBox.critical(self, "BookRebuilder", f"La reconstrucción falló:\n{message}")

    @Slot()
    def _on_cancelled(self) -> None:
        self._set_phase(None)
        self.progress.setValue(0)
        self.progress_msg.setText("Cancelado. No se ha escrito ninguna salida.")

    def _cleanup_thread(self) -> None:
        if self._thread is not None:
            self._thread.deleteLater()
        if self._worker is not None:
            self._worker.deleteLater()
        self._thread = None
        self._worker = None
        self._update_buttons()

    def _set_phase(self, phase: str | None) -> None:
        for key, lbl in self.phase_labels.items():
            active = key == phase
            lbl.setStyleSheet(
                "padding:3px; border-radius:4px; background:#2f6fde; color:white; font-weight:bold;"
                if active
                else "padding:3px; color:palette(mid);"
            )

    def _update_buttons(self) -> None:
        busy = self._thread is not None
        has_input = self.input_path is not None
        self.run_btn.setEnabled(has_input and not busy)
        self.test_btn.setEnabled(has_input and not busy)
        self.cancel_btn.setEnabled(busy)
        self.open_btn.setEnabled(not busy)
        self.settings.setEnabled(not busy)
        self.open_out_btn.setEnabled(self.report is not None and not busy)
        self.save_report_btn.setEnabled(self.report is not None and not busy)

    def open_output(self) -> None:
        if self.report is not None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.report.dst)))

    def save_report(self) -> None:
        if self.report is None:
            return
        start = str(self.report.dst.with_name(self.report.dst.stem + ".informe.txt"))
        name, _ = QFileDialog.getSaveFileName(self, "Guardar informe", start, "Texto (*.txt)")
        if name:
            Path(name).write_text(self.report.detail_text(), encoding="utf-8")

    def closeEvent(self, event):  # noqa: N802 (API de Qt)
        if self._thread is not None:
            ans = QMessageBox.question(self, "BookRebuilder", "Hay una reconstrucción en curso. ¿Cancelarla y salir?")
            if ans != QMessageBox.StandardButton.Yes:
                event.ignore()
                return
            if self._worker is not None:
                self._worker.cancel()
            self._thread.quit()
            self._thread.wait()
        self._tmpdir.cleanup()
        event.accept()
