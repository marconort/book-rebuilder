"""Punto de entrada de la GUI: ``bookrebuilder-gui [libro.pdf]``."""

from __future__ import annotations

import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv if argv is None else argv)
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("error: la GUI necesita PySide6 (pip install 'bookrebuilder[gui]')", file=sys.stderr)
        return 2
    from .main_window import MainWindow

    app = QApplication.instance() or QApplication(argv)
    app.setApplicationName("BookRebuilder")
    win = MainWindow()
    win.show()
    for arg in argv[1:]:
        path = Path(arg)
        if path.suffix.lower() == ".pdf" and path.is_file():
            win.load_input(path)
            break
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
