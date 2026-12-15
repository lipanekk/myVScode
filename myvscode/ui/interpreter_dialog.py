"""Dialog for choosing the Python interpreter that runs scripts."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from myvscode.runner.interpreter import InterpreterInfo, candidate_interpreters, probe_interpreter
from myvscode.theme import THEME


class InterpreterDialog(QDialog):
    def __init__(self, current: str | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Select Python Interpreter")
        self.setMinimumWidth(560)
        self._selected: InterpreterInfo | None = None

        self._status = QLabel()
        self._status.setWordWrap(True)

        self._path = QComboBox()
        self._path.setEditable(True)
        self._path.addItems(candidate_interpreters())
        self._path.setCurrentText(current or "")
        self._path.currentTextChanged.connect(lambda _text: self._status.clear())

        browse = QPushButton("Browse…")
        browse.clicked.connect(self._browse)
        test = QPushButton("Test")
        test.clicked.connect(self._test)

        row = QHBoxLayout()
        row.addWidget(self._path, 1)
        row.addWidget(browse)
        row.addWidget(test)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Python executable used to run your scripts:"))
        layout.addLayout(row)
        layout.addWidget(self._status)
        layout.addStretch(1)
        layout.addWidget(buttons)

    def selected(self) -> InterpreterInfo | None:
        return self._selected

    def accept(self) -> None:
        info = self._test()
        if info is not None:
            self._selected = info
            super().accept()

    def _browse(self) -> None:
        name_filter = (
            "Python (python*.exe);;All files (*)" if sys.platform == "win32" else "All files (*)"
        )
        path, _ = QFileDialog.getOpenFileName(
            self, "Select Python Interpreter", self._path.currentText(), name_filter
        )
        if path:
            self._path.setCurrentText(path)
            self._test()

    def _test(self) -> InterpreterInfo | None:
        path = self._path.currentText().strip()
        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            info = probe_interpreter(path)
        finally:
            QGuiApplication.restoreOverrideCursor()
        if info is None:
            self._status.setStyleSheet(f"color: {THEME.stop};")
            self._status.setText("This is not a working Python interpreter.")
        else:
            self._status.setStyleSheet(f"color: {THEME.run};")
            self._status.setText(f"✓ {info.label}")
        return info
