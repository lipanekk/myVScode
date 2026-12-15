"""Status bar: run state, cursor position, encoding, line endings and interpreter."""

from __future__ import annotations

from PySide6.QtWidgets import QLabel, QStatusBar, QToolButton, QWidget

from myvscode.runner.interpreter import InterpreterInfo
from myvscode.theme import THEME


class StatusBar(QStatusBar):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizeGripEnabled(False)

        self._run_state = QLabel()
        self._position = QLabel()
        self._encoding = QLabel()
        self._newline = QLabel()
        self.interpreter_button = QToolButton()
        self.interpreter_button.setAutoRaise(True)

        self._position.setToolTip("Cursor position")
        self._encoding.setToolTip("File encoding")
        self._newline.setToolTip("Line endings")

        for widget in (
            self._run_state,
            self._position,
            self._encoding,
            self._newline,
            self.interpreter_button,
        ):
            self.addPermanentWidget(widget)

        self.set_running(False)
        self.set_cursor_position(1, 1)
        self.set_file_info("UTF-8", "LF")
        self.set_interpreter(None)

    def set_cursor_position(self, line: int, column: int) -> None:
        self._position.setText(f"Ln {line}, Col {column}")

    def set_file_info(self, encoding_label: str, newline_label: str) -> None:
        self._encoding.setText(encoding_label)
        self._newline.setText(newline_label)

    def set_interpreter(self, info: InterpreterInfo | None) -> None:
        if info is None:
            self.interpreter_button.setText("No Python interpreter")
            self.interpreter_button.setToolTip("Click to select a Python interpreter")
        else:
            self.interpreter_button.setText(info.label)
            self.interpreter_button.setToolTip(f"{info.path}\nClick to change the interpreter")

    def set_running(self, running: bool) -> None:
        if running:
            self._run_state.setText("● Running")
            self._run_state.setStyleSheet(f"color: {THEME.run};")
        else:
            self._run_state.setText("Ready")
            self._run_state.setStyleSheet("")

    def text_of(self, part: str) -> str:
        """Text of one status part (``position``, ``encoding``, ...); used by tests."""
        labels = {
            "run_state": self._run_state.text(),
            "position": self._position.text(),
            "encoding": self._encoding.text(),
            "newline": self._newline.text(),
            "interpreter": self.interpreter_button.text(),
        }
        return labels[part]
