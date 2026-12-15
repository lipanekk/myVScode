"""Python code editor widget: line numbers, highlighting and smart editing keys."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import (
    QColor,
    QKeyEvent,
    QPainter,
    QPaintEvent,
    QResizeEvent,
    QTextBlock,
    QTextCharFormat,
    QTextCursor,
    QTextFormat,
)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from myvscode.editor import python_editing as pe
from myvscode.editor.line_number_area import LineNumberArea
from myvscode.highlighting.python_highlighter import PythonHighlighter
from myvscode.theme import THEME, editor_font

_GUTTER_LEFT_PADDING = 14
_GUTTER_RIGHT_PADDING = 12
_COMMAND_MODIFIERS = (
    Qt.KeyboardModifier.ControlModifier
    | Qt.KeyboardModifier.AltModifier
    | Qt.KeyboardModifier.MetaModifier
)


class CodeEditor(QPlainTextEdit):
    """A :class:`QPlainTextEdit` tuned for writing Python."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFont(editor_font())
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * pe.INDENT_WIDTH)
        self.setCursorWidth(2)

        self._line_number_area = LineNumberArea(self)
        self._highlighter = PythonHighlighter(self.document())

        self.blockCountChanged.connect(self._update_line_number_area_width)
        self.updateRequest.connect(self._update_line_number_area)
        self.cursorPositionChanged.connect(self._highlight_current_line)
        self._update_line_number_area_width()
        self._highlight_current_line()

    # --- Public API ----------------------------------------------------------------

    def cursor_line_column(self) -> tuple[int, int]:
        """1-based line and column of the cursor."""
        cursor = self.textCursor()
        return cursor.blockNumber() + 1, cursor.positionInBlock() + 1

    def indent_selection(self) -> None:
        self._transform_lines(pe.indent_lines)

    def dedent_selection(self) -> None:
        self._transform_lines(pe.dedent_lines)

    def toggle_comment(self) -> None:
        self._transform_lines(pe.toggle_comment)

    # --- Line numbers --------------------------------------------------------------

    def line_number_area_width(self) -> int:
        digits = max(3, len(str(max(1, self.blockCount()))))
        return (
            _GUTTER_LEFT_PADDING
            + self.fontMetrics().horizontalAdvance("9") * digits
            + _GUTTER_RIGHT_PADDING
        )

    def paint_line_numbers(self, event: QPaintEvent) -> None:
        painter = QPainter(self._line_number_area)
        painter.fillRect(event.rect(), QColor(THEME.gutter_background))
        painter.setFont(self.font())

        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        bottom = top + round(self.blockBoundingRect(block).height())
        current = self.textCursor().blockNumber()
        width = self._line_number_area.width() - _GUTTER_RIGHT_PADDING
        height = self.fontMetrics().height()
        normal, active = QColor(THEME.line_number), QColor(THEME.line_number_active)

        while block.isValid() and top <= event.rect().bottom():
            if block.isVisible() and bottom >= event.rect().top():
                painter.setPen(active if number == current else normal)
                painter.drawText(
                    0, top, width, height, Qt.AlignmentFlag.AlignRight, str(number + 1)
                )
            block = block.next()
            top = bottom
            bottom = top + round(self.blockBoundingRect(block).height())
            number += 1
        painter.end()

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802 (Qt override)
        super().resizeEvent(event)
        rect = self.contentsRect()
        self._line_number_area.setGeometry(
            QRect(rect.left(), rect.top(), self.line_number_area_width(), rect.height())
        )

    def _update_line_number_area_width(self, _block_count: int = 0) -> None:
        self.setViewportMargins(self.line_number_area_width(), 0, 0, 0)

    def _update_line_number_area(self, rect: QRect, dy: int) -> None:
        if dy:
            self._line_number_area.scroll(0, dy)
        else:
            self._line_number_area.update(
                0, rect.y(), self._line_number_area.width(), rect.height()
            )
        if rect.contains(self.viewport().rect()):
            self._update_line_number_area_width()

    def _highlight_current_line(self) -> None:
        selection = QTextEdit.ExtraSelection()
        fmt = QTextCharFormat()
        fmt.setBackground(QColor(THEME.current_line))
        fmt.setProperty(QTextFormat.Property.FullWidthSelection, True)
        selection.format = fmt
        cursor = self.textCursor()
        cursor.clearSelection()
        selection.cursor = cursor
        self.setExtraSelections([selection])
        self._line_number_area.update()

    # --- Keyboard handling -----------------------------------------------------------

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802 (Qt override)
        if not self.isReadOnly() and self._handle_key(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def _handle_key(self, event: QKeyEvent) -> bool:
        """Python-specific key handling. Returns ``True`` when the key was consumed."""
        key = event.key()
        command = bool(event.modifiers() & _COMMAND_MODIFIERS)

        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not command:
            self._insert_newline()
            return True
        if key == Qt.Key.Key_Tab and not command:
            self._insert_tab()
            return True
        if key == Qt.Key.Key_Backtab and not command:
            self.dedent_selection()
            return True
        if key == Qt.Key.Key_Backspace and not command:
            return self._smart_backspace()

        # No modifier check here: AltGr (Ctrl+Alt on Windows) types brackets on many
        # keyboard layouts, including Czech.
        text = event.text()
        if len(text) == 1 and text in pe.AUTO_PAIR_CHARS:
            return self._insert_pair_char(text)
        return False

    def _insert_newline(self) -> None:
        with self._editing() as cursor:
            cursor.removeSelectedText()
            before, after = self._line_context(cursor)
            self._apply(cursor, pe.on_enter(before, after))

    def _insert_tab(self) -> None:
        if self._selection_spans_lines():
            self.indent_selection()
            return
        with self._editing() as cursor:
            start = cursor.selectionStart()
            block = self.document().findBlock(start)
            before, _ = pe.split_at_utf16(block.text(), start - block.position())
            cursor.insertText(pe.spaces_for_tab(len(before)))

    def _smart_backspace(self) -> bool:
        cursor = self.textCursor()
        if cursor.hasSelection():
            return False
        edit = pe.on_backspace(*self._line_context(cursor))
        if edit is None:
            return False
        with self._editing() as cursor:
            self._apply(cursor, edit)
        return True

    def _insert_pair_char(self, char: str) -> bool:
        cursor = self.textCursor()
        if cursor.hasSelection():
            if char not in pe.OPENING_CHARS:
                return False
            with self._editing() as cursor:
                selected = cursor.selectedText()
                inner_start = cursor.selectionStart() + 1
                cursor.insertText(pe.wrap_selection(char, selected))
                cursor.setPosition(inner_start)
                cursor.setPosition(
                    inner_start + pe.utf16_len(selected), QTextCursor.MoveMode.KeepAnchor
                )
            return True

        edit = pe.on_character(char, *self._line_context(cursor))
        if edit is None:
            return False
        with self._editing() as cursor:
            self._apply(cursor, edit)
        return True

    # --- Editing helpers -------------------------------------------------------------

    @contextmanager
    def _editing(self) -> Iterator[QTextCursor]:
        """Group changes made through the yielded cursor into one undo step."""
        cursor = self.textCursor()
        cursor.beginEditBlock()
        try:
            yield cursor
        finally:
            cursor.endEditBlock()
            self.setTextCursor(cursor)
            self.ensureCursorVisible()

    @staticmethod
    def _line_context(cursor: QTextCursor) -> tuple[str, str]:
        return pe.split_at_utf16(cursor.block().text(), cursor.positionInBlock())

    @staticmethod
    def _apply(cursor: QTextCursor, edit: pe.Edit) -> None:
        position = cursor.position()
        start = position - edit.delete_before
        if edit.delete_before or edit.delete_after:
            cursor.setPosition(start)
            cursor.setPosition(position + edit.delete_after, QTextCursor.MoveMode.KeepAnchor)
            cursor.removeSelectedText()
        if edit.text:
            cursor.insertText(edit.text)
        cursor.setPosition(start + edit.cursor_offset)

    def _selection_spans_lines(self) -> bool:
        first, last = self._selected_blocks()
        return last.blockNumber() > first.blockNumber()

    def _selected_blocks(self) -> tuple[QTextBlock, QTextBlock]:
        cursor = self.textCursor()
        document = self.document()
        first = document.findBlock(cursor.selectionStart())
        last = document.findBlock(cursor.selectionEnd())
        # A selection ending at the very start of a line does not include that line.
        if (
            cursor.hasSelection()
            and last.blockNumber() > first.blockNumber()
            and cursor.selectionEnd() == last.position()
        ):
            last = last.previous()
        return first, last

    def _transform_lines(self, transform: Callable[[list[str]], list[str]]) -> None:
        """Apply ``transform`` to the selected lines (or the cursor's line).

        Only the changed part of each line is replaced, so Qt keeps the user's
        cursor and selection in place.
        """
        first, last = self._selected_blocks()
        blocks: list[QTextBlock] = []
        block = first
        while block.isValid() and block.blockNumber() <= last.blockNumber():
            blocks.append(block)
            block = block.next()

        old_lines = [block.text() for block in blocks]
        new_lines = transform(old_lines)
        if new_lines == old_lines:
            return

        cursor = QTextCursor(self.document())
        cursor.beginEditBlock()
        for block, old, new in zip(blocks, old_lines, new_lines, strict=True):
            if old != new:
                _replace_changed_part(cursor, block, old, new)
        cursor.endEditBlock()
        self.ensureCursorVisible()


def _replace_changed_part(cursor: QTextCursor, block: QTextBlock, old: str, new: str) -> None:
    limit = min(len(old), len(new))
    prefix = 0
    while prefix < limit and old[prefix] == new[prefix]:
        prefix += 1
    suffix = 0
    while suffix < limit - prefix and old[-1 - suffix] == new[-1 - suffix]:
        suffix += 1
    start = block.position() + pe.utf16_len(old[:prefix])
    end = block.position() + pe.utf16_len(old[: len(old) - suffix])
    cursor.setPosition(start)
    cursor.setPosition(end, QTextCursor.MoveMode.KeepAnchor)
    cursor.insertText(new[prefix : len(new) - suffix])
