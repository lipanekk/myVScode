"""Console panel: live script output plus a line for sending input to the script."""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum, auto
from typing import TypeVar

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QAction, QColor, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from myvscode.theme import CONSOLE_FONT_SIZE, THEME, editor_font

_W = TypeVar("_W", bound=QWidget)


def _named(widget: _W, name: str) -> _W:
    """Set the Qt object name (used by the style sheet) and return the widget."""
    widget.setObjectName(name)
    return widget


class OutputKind(Enum):
    STDOUT = auto()
    STDERR = auto()
    STDIN = auto()
    INFO = auto()
    SUCCESS = auto()
    FAILURE = auto()


_KIND_COLORS: dict[OutputKind, str] = {
    OutputKind.STDOUT: THEME.console_stdout,
    OutputKind.STDERR: THEME.console_stderr,
    OutputKind.STDIN: THEME.console_stdin,
    OutputKind.INFO: THEME.console_info,
    OutputKind.SUCCESS: THEME.console_success,
    OutputKind.FAILURE: THEME.console_stderr,
}


class OutputPanel(QWidget):
    """Shows output in batches so that very chatty scripts cannot freeze the UI."""

    input_submitted = Signal(str)

    MAX_BLOCKS = 5000
    FLUSH_INTERVAL_MS = 30
    MAX_PENDING_CHARS = 200_000

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pending: list[tuple[OutputKind, str]] = []
        self._pending_chars = 0
        self._truncated = False
        self._last_char = "\n"
        self._formats = {kind: self._make_format(kind) for kind in OutputKind}

        self._header = _named(QWidget(), "outputHeader")
        self._header_layout = QHBoxLayout(self._header)
        self._header_layout.setContentsMargins(10, 2, 6, 2)
        self._header_layout.addWidget(_named(QLabel("OUTPUT"), "outputTitle"))
        self._header_layout.addStretch(1)

        self._console = _named(QPlainTextEdit(), "console")
        self._console.setReadOnly(True)
        self._console.setUndoRedoEnabled(False)
        self._console.setMaximumBlockCount(self.MAX_BLOCKS)
        self._console.setFont(editor_font(CONSOLE_FONT_SIZE))

        input_row = _named(QWidget(), "consoleInputRow")
        input_layout = QHBoxLayout(input_row)
        input_layout.setContentsMargins(0, 0, 0, 0)
        input_layout.setSpacing(4)
        input_layout.addWidget(_named(QLabel("›"), "consolePrompt"))
        self._input = _named(QLineEdit(), "consoleInput")
        self._input.setFont(editor_font(CONSOLE_FONT_SIZE))
        self._input.setPlaceholderText("Input for the running script – press Enter to send")
        self._input.returnPressed.connect(self._submit_input)
        input_layout.addWidget(self._input, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._header)
        layout.addWidget(self._console, 1)
        layout.addWidget(input_row)

        self._flush_timer = QTimer(self)
        self._flush_timer.setSingleShot(True)
        self._flush_timer.setInterval(self.FLUSH_INTERVAL_MS)
        self._flush_timer.timeout.connect(self.flush)

        self.set_running(False)

    # --- Public API ----------------------------------------------------------------

    @property
    def input_line(self) -> QLineEdit:
        return self._input

    def add_header_actions(self, actions: Iterable[QAction]) -> None:
        """Show ``actions`` (Run, Stop, Clear, ...) as buttons in the panel header."""
        for action in actions:
            button = QToolButton()
            button.setDefaultAction(action)
            name = action.objectName()
            if name in ("run", "stop"):
                button.setObjectName(f"{name}Button")
            self._header_layout.addWidget(button)

    def append(self, text: str, kind: OutputKind = OutputKind.STDOUT) -> None:
        """Queue ``text`` for display; it is drawn on the next flush (~30 ms)."""
        if not text:
            return
        if len(text) > self.MAX_PENDING_CHARS:
            text = text[-self.MAX_PENDING_CHARS :]
            self._truncated = True
        self._pending.append((kind, text))
        self._pending_chars += len(text)
        while self._pending_chars > self.MAX_PENDING_CHARS and len(self._pending) > 1:
            _, dropped = self._pending.pop(0)
            self._pending_chars -= len(dropped)
            self._truncated = True
        self._last_char = text[-1]
        if not self._flush_timer.isActive():
            self._flush_timer.start()

    def append_line(self, text: str, kind: OutputKind = OutputKind.INFO) -> None:
        """Append ``text`` on a line of its own."""
        prefix = "" if self._last_char == "\n" else "\n"
        self.append(f"{prefix}{text}\n", kind)

    def flush(self) -> None:
        self._flush_timer.stop()
        if not self._pending:
            return
        scrollbar = self._console.verticalScrollBar()
        at_bottom = scrollbar.value() >= scrollbar.maximum() - 4

        cursor = QTextCursor(self._console.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.beginEditBlock()
        if self._truncated:
            cursor.insertText("[… earlier output skipped …]\n", self._formats[OutputKind.INFO])
            self._truncated = False
        for kind, text in self._merged_pending():
            cursor.insertText(text, self._formats[kind])
        cursor.endEditBlock()
        self._pending.clear()
        self._pending_chars = 0

        if at_bottom:
            scrollbar.setValue(scrollbar.maximum())

    def clear(self) -> None:
        self._pending.clear()
        self._pending_chars = 0
        self._truncated = False
        self._last_char = "\n"
        self._console.clear()

    def text(self) -> str:
        """Everything shown in the console (pending output included)."""
        self.flush()
        return self._console.toPlainText()

    def set_running(self, running: bool) -> None:
        self._input.setEnabled(running)
        if not running:
            self._input.clear()

    # --- Internals -------------------------------------------------------------------

    def _merged_pending(self) -> list[tuple[OutputKind, str]]:
        merged: list[tuple[OutputKind, str]] = []
        for kind, text in self._pending:
            if merged and merged[-1][0] is kind:
                merged[-1] = (kind, merged[-1][1] + text)
            else:
                merged.append((kind, text))
        return merged

    def _submit_input(self) -> None:
        text = self._input.text()
        self._input.clear()
        self.append(text + "\n", OutputKind.STDIN)
        self.input_submitted.emit(text)

    @staticmethod
    def _make_format(kind: OutputKind) -> QTextCharFormat:
        fmt = QTextCharFormat()
        fmt.setForeground(QColor(_KIND_COLORS[kind]))
        if kind is OutputKind.INFO:
            fmt.setFontItalic(True)
        return fmt
