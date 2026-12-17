"""GUI (Fase 4) en modo offscreen: carga, análisis, ajustes -> JobConfig,
reconstrucción completa en hilo, prueba de una página, informe y cancelación."""

from __future__ import annotations

import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from bookrebuilder.gui.main_window import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _wait(qapp, cond, timeout=180.0):
    t0 = time.monotonic()
    while not cond():
        qapp.processEvents()
        if time.monotonic() - t0 > timeout:
            raise AssertionError("tiempo de espera agotado")
        time.sleep(0.02)


def test_settings_map_to_job_config(qapp, tmp_path):
    win = MainWindow()
    s = win.settings
    s.pages.setText("1-2")
    s.mode.setCurrentText("conservative")
    s.font.setCurrentText("DejaVu Serif")
    s.min_conf.setValue(55)
    cfg = s.to_config(tmp_path / "a.pdf", tmp_path / "b.pdf")
    assert cfg.pages == {1, 2}
    assert cfg.mode == "conservative"
    assert cfg.font == "DejaVu Serif"
    assert cfg.font_headings is None
    assert cfg.font_auto == "document"
    assert cfg.min_word_conf == 55
    assert cfg.page_min_conf is None
    assert cfg.keep_dubious_figures is None
    s.pages.setText("5-1")
    with pytest.raises(ValueError):
        s.to_config(tmp_path / "a.pdf", tmp_path / "b.pdf")
    win.close()


def test_full_job_from_gui(qapp, tmp_path, scanned_pdf):
    scan, _ = scanned_pdf
    win = MainWindow()
    win.show()
    win.load_input(scan)
    assert win.compare.left.has_image()
    _wait(qapp, lambda: bool(win.infos))
    assert "A reconstruir: 3" in win.info_label.text()

    win.settings.workers.setValue(2)
    win.run_current_page()
    _wait(qapp, lambda: win._thread is None)
    assert win.compare.right.has_image()
    assert "prueba" in win.compare.right_title.text()

    out = tmp_path / "salida.pdf"
    win.output_edit.setText(str(out))
    win.run_full()
    assert win._thread is not None
    _wait(qapp, lambda: win._thread is None)
    assert win.report is not None and out.exists()
    assert win.page_table.rowCount() == 3
    assert out.with_name("salida.informe.txt").exists()
    assert win.compare.right.has_image()
    assert win.open_out_btn.isEnabled()
    win.close()


def test_cancel_from_gui(qapp, tmp_path, scanned_pdf):
    scan, _ = scanned_pdf
    win = MainWindow()
    win.load_input(scan)
    out = tmp_path / "cancel.pdf"
    win.output_edit.setText(str(out))
    win.run_full()
    win.cancel_job()
    _wait(qapp, lambda: win._thread is None)
    assert not out.exists()
    assert "Cancelado" in win.progress_msg.text()
    win.close()


def test_drop_anywhere_not_swallowed_by_children(qapp):
    """El drag&drop de un PDF debe funcionar en toda la ventana, no solo en el
    campo de entrada: los hijos (vistas, tabla, informe) no se tragan los drops."""
    win = MainWindow()
    for w in (win.input_edit, win.output_edit, win.report_text, win.page_table):
        assert not w.acceptDrops()
    assert not win.compare.left.acceptDrops()
    assert not win.compare.right.acceptDrops()
    assert win.acceptDrops()
    win.close()
