"""Vista previa comparativa original | reconstruido con zoom y desplazamiento
sincronizados y navegación por páginas."""

from __future__ import annotations

from pathlib import Path

import pymupdf
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsPixmapItem,
    QGraphicsScene,
    QGraphicsView,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

MIN_ZOOM = 0.1
MAX_ZOOM = 6.0


def render_page(path: Path, index: int, zoom: float, dpr: float = 1.0) -> QImage | None:
    """Renderiza una página a ``zoom`` (1.0 = 72 dpi) como QImage RGB."""
    try:
        with pymupdf.open(path) as doc:
            if not 0 <= index < doc.page_count:
                return None
            pix = doc[index].get_pixmap(matrix=pymupdf.Matrix(zoom * dpr, zoom * dpr), colorspace=pymupdf.csRGB)
    except Exception:
        return None
    img = QImage(pix.samples, pix.width, pix.height, pix.stride, QImage.Format.Format_RGB888).copy()
    img.setDevicePixelRatio(dpr)
    return img


class PageView(QGraphicsView):
    """Vista de una página; Ctrl+rueda hace zoom (la vista emite la petición y el
    comparador aplica el mismo zoom a ambos lados)."""

    zoom_requested = Signal(float)

    def __init__(self, placeholder: str):
        super().__init__()
        self.setScene(QGraphicsScene(self))
        self.setAcceptDrops(False)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setBackgroundBrush(Qt.GlobalColor.darkGray)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self._item = QGraphicsPixmapItem()
        self.scene().addItem(self._item)
        self._placeholder = self.scene().addText(placeholder)
        self._placeholder.setDefaultTextColor(Qt.GlobalColor.white)

    def set_image(self, img: QImage | None, placeholder: str = "") -> None:
        if img is None:
            self._item.setPixmap(QPixmap())
            self._placeholder.setPlainText(placeholder)
            self._placeholder.setVisible(True)
            self.scene().setSceneRect(self._placeholder.boundingRect())
            return
        self._placeholder.setVisible(False)
        self._item.setPixmap(QPixmap.fromImage(img))
        self.scene().setSceneRect(self._item.boundingRect())

    def has_image(self) -> bool:
        return not self._item.pixmap().isNull()

    def wheelEvent(self, event):  # noqa: N802 (API de Qt)
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            self.zoom_requested.emit(1.15 if event.angleDelta().y() > 0 else 1 / 1.15)
            event.accept()
            return
        super().wheelEvent(event)


class ComparisonView(QWidget):
    """Original a la izquierda, reconstruido a la derecha: mismo zoom, mismo
    desplazamiento, misma página."""

    page_changed = Signal(int)

    def __init__(self):
        super().__init__()
        self.original: Path | None = None
        self.rebuilt: Path | None = None
        self.rebuilt_label = "reconstruido"
        self.page_count = 0
        self.zoom = 1.0
        self._syncing = False

        self.left = PageView("Arrastra un PDF escaneado a la ventana o usa «Abrir…»")
        self.right = PageView("Aún no hay reconstrucción")
        self.left_title = QLabel("Original")
        self.right_title = QLabel("Reconstruido")
        for lbl in (self.left_title, self.right_title):
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        split = QSplitter(Qt.Orientation.Horizontal)
        for title, view in ((self.left_title, self.left), (self.right_title, self.right)):
            box = QWidget()
            lay = QVBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.addWidget(title)
            lay.addWidget(view)
            split.addWidget(box)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 1)
        split.setChildrenCollapsible(False)
        self._split = split

        self.prev_btn = QPushButton("◀")
        self.next_btn = QPushButton("▶")
        self.page_spin = QSpinBox()
        self.page_spin.setMinimum(1)
        self.page_spin.setMaximum(1)
        self.page_total = QLabel("/ 0")
        self.zoom_out_btn = QPushButton("−")
        self.zoom_in_btn = QPushButton("+")
        self.fit_btn = QPushButton("Ajustar ancho")
        self.zoom_label = QLabel("100 %")

        nav = QHBoxLayout()
        nav.addWidget(QLabel("Página"))
        for w in (self.prev_btn, self.page_spin, self.page_total, self.next_btn):
            nav.addWidget(w)
        nav.addStretch(1)
        nav.addWidget(QLabel("Zoom (Ctrl+rueda)"))
        for w in (self.zoom_out_btn, self.zoom_label, self.zoom_in_btn, self.fit_btn):
            nav.addWidget(w)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.addLayout(nav)
        root.addWidget(split, 1)

        self.prev_btn.clicked.connect(lambda: self.page_spin.setValue(self.page_spin.value() - 1))
        self.next_btn.clicked.connect(lambda: self.page_spin.setValue(self.page_spin.value() + 1))
        self.page_spin.valueChanged.connect(self._on_page)
        self.zoom_in_btn.clicked.connect(lambda: self.set_zoom(self.zoom * 1.25))
        self.zoom_out_btn.clicked.connect(lambda: self.set_zoom(self.zoom / 1.25))
        self.fit_btn.clicked.connect(self.fit_width)
        for v in (self.left, self.right):
            v.zoom_requested.connect(lambda f: self.set_zoom(self.zoom * f))
        for a, b in ((self.left, self.right), (self.right, self.left)):
            a.horizontalScrollBar().valueChanged.connect(lambda val, b=b: self._sync(b.horizontalScrollBar(), val))
            a.verticalScrollBar().valueChanged.connect(lambda val, b=b: self._sync(b.verticalScrollBar(), val))

        self._render_timer = QTimer(self)
        self._render_timer.setSingleShot(True)
        self._render_timer.setInterval(60)
        self._render_timer.timeout.connect(self.refresh)

    @property
    def page_index(self) -> int:
        return self.page_spin.value() - 1

    def _sync(self, other_bar, value: int) -> None:
        if self._syncing:
            return
        self._syncing = True
        other_bar.setValue(value)
        self._syncing = False

    def resizeEvent(self, event):  # noqa: N802 (API de Qt)
        super().resizeEvent(event)
        half = max(1, self._split.width() // 2)
        self._split.setSizes([half, half])

    def set_original(self, path: Path | None, page_count: int) -> None:
        self.original = path
        self.rebuilt = None
        self.page_count = page_count
        self.page_spin.blockSignals(True)
        self.page_spin.setMaximum(max(1, page_count))
        self.page_spin.setValue(1)
        self.page_spin.blockSignals(False)
        self.page_total.setText(f"/ {page_count}")
        self.fit_width()
        self._render_timer.stop()
        self.refresh()

    def set_rebuilt(self, path: Path | None, label: str = "reconstruido") -> None:
        self.rebuilt = path
        self.rebuilt_label = label
        self.right_title.setText(label.capitalize())
        self.refresh()

    def go_to(self, page_index: int) -> None:
        self.page_spin.setValue(page_index + 1)

    def _on_page(self, _value: int) -> None:
        self.refresh()
        self.page_changed.emit(self.page_index)

    def set_zoom(self, zoom: float) -> None:
        zoom = max(MIN_ZOOM, min(MAX_ZOOM, zoom))
        if abs(zoom - self.zoom) < 1e-3:
            return
        self.zoom = zoom
        self.zoom_label.setText(f"{zoom * 100:.0f} %")
        self._render_timer.start()

    def fit_width(self) -> None:
        if self.original is None:
            return
        try:
            with pymupdf.open(self.original) as doc:
                width_pt = doc[min(self.page_index, doc.page_count - 1)].rect.width
        except Exception:
            return
        avail = max(200, self.left.viewport().width() - 24)
        self.zoom = 0.0
        self.set_zoom(avail / max(1.0, width_pt))

    def refresh(self) -> None:
        dpr = self.devicePixelRatioF() or 1.0
        idx = self.page_index
        if self.original is not None:
            self.left.set_image(render_page(self.original, idx, self.zoom, dpr), "No se pudo renderizar")
        else:
            self.left.set_image(None, "Arrastra un PDF escaneado a la ventana o usa «Abrir…»")
        if self.rebuilt is not None:
            self.right.set_image(render_page(self.rebuilt, idx, self.zoom, dpr), "Página no disponible")
        else:
            self.right.set_image(None, "Aún no hay reconstrucción")
        self.prev_btn.setEnabled(idx > 0)
        self.next_btn.setEnabled(idx + 1 < self.page_count)
