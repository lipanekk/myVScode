"""Application entry point."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtWidgets import QApplication

from myvscode import APP_NAME, __version__
from myvscode.ui.main_window import MainWindow
from myvscode.ui.stylesheet import apply_theme


def create_application(argv: Sequence[str]) -> QApplication:
    QApplication.setApplicationName(APP_NAME)
    QApplication.setOrganizationName(APP_NAME)
    QApplication.setApplicationVersion(__version__)
    app = QApplication(list(argv))
    apply_theme(app)
    return app


def main(argv: Sequence[str] | None = None) -> int:
    """Start the editor. Extra command-line arguments are files to open."""
    args = list(sys.argv if argv is None else argv)
    app = create_application(args)
    window = MainWindow()
    window.open_files([Path(arg) for arg in args[1:] if not arg.startswith("-")])
    window.show()
    return app.exec()
