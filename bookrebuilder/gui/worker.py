"""Ejecución de ``run_job`` en un hilo de Qt, con señales de progreso y cancelación."""

from __future__ import annotations

import threading

from PySide6.QtCore import QObject, Signal, Slot

from ..core.config import JobConfig
from ..core.pipeline import JobCancelled, run_job
from ..core.strip import run_strip_job


class JobWorker(QObject):
    """Envuelve ``run_job``: las señales cruzan de hilo con conexión en cola, así
    la GUI nunca toca el motor desde el hilo de la interfaz ni al revés."""

    progress = Signal(str, int, int, str)
    finished = Signal(object)
    failed = Signal(str)
    cancelled = Signal()

    def __init__(self, cfg: JobConfig, tag: str = "job"):
        super().__init__()
        self.cfg = cfg
        self.tag = tag
        self._cancel = threading.Event()

    def cancel(self) -> None:
        """Pide cancelar; el motor lo comprueba entre páginas."""
        self._cancel.set()

    @Slot()
    def run(self) -> None:
        try:
            if self.cfg.strip_ocr_layer:
                report = run_strip_job(self.cfg, progress_cb=self.progress.emit, cancel_event=self._cancel)
            else:
                report = run_job(self.cfg, progress_cb=self.progress.emit, cancel_event=self._cancel)
        except JobCancelled:
            self.cancelled.emit()
            return
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")
            return
        self.finished.emit(report)
