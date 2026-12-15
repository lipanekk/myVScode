"""Incremental syntax highlighter for Python source code."""

from __future__ import annotations

import builtins
import keyword
import re
from collections.abc import Iterable
from enum import IntEnum

from PySide6.QtGui import QColor, QSyntaxHighlighter, QTextCharFormat, QTextDocument

from myvscode.theme import THEME


class BlockState(IntEnum):
    """Per-line state carried to the next line (multi-line strings)."""

    NORMAL = 0
    TRIPLE_SINGLE = 1  # inside '''...'''
    TRIPLE_DOUBLE = 2  # inside """..."""


_CONSTANTS = frozenset({"True", "False", "None"})
_KEYWORDS = frozenset(keyword.kwlist) - _CONSTANTS
_BUILTINS = frozenset(name for name in dir(builtins) if not name.startswith("_")) - frozenset(
    keyword.kwlist
)


def _alternatives(words: Iterable[str]) -> str:
    return "|".join(sorted((re.escape(word) for word in words), key=len, reverse=True))


_NUMBER = re.compile(
    r"(?<![\w.])(?:0[xX][0-9a-fA-F_]+|0[oO][0-7_]+|0[bB][01_]+"
    r"|(?:\d[\d_]*(?:\.[\d_]*)?|\.\d[\d_]*)(?:[eE][+-]?\d[\d_]*)?[jJ]?)(?![\w.])"
)
# One left-to-right scan finds whichever comes first: a comment or a string start.
_STRING_OR_COMMENT = re.compile(
    r"(?P<comment>\#)"
    r"|(?P<prefix>(?<!\w)(?i:rb|br|fr|rf|tr|rt|r|b|u|f|t))?(?P<quote>'''|\"\"\"|'|\")"
)


def _make_format(color: str, *, italic: bool = False) -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setForeground(QColor(color))
    if italic:
        fmt.setFontItalic(True)
    return fmt


def _find_closing(text: str, start: int, delimiter: str) -> int:
    """Index just past the closing ``delimiter``, or -1 if the string continues."""
    index = start
    while index < len(text):
        if text[index] == "\\":
            index += 2
            continue
        if text.startswith(delimiter, index):
            return index + len(delimiter)
        index += 1
    return -1


def _utf16_offsets(text: str) -> list[int] | None:
    """Map code point indexes to UTF-16 offsets, or ``None`` when they are equal."""
    if all(ord(char) <= 0xFFFF for char in text):
        return None
    offsets = [0]
    for char in text:
        offsets.append(offsets[-1] + (2 if ord(char) > 0xFFFF else 1))
    return offsets


class PythonHighlighter(QSyntaxHighlighter):
    """Highlights keywords, strings, comments, numbers, decorators and more."""

    def __init__(self, document: QTextDocument) -> None:
        super().__init__(document)
        keyword_format = _make_format(THEME.syntax_keyword)
        self._string_format = _make_format(THEME.syntax_string)
        self._comment_format = _make_format(THEME.syntax_comment, italic=True)
        self._offsets: list[int] | None = None

        # (pattern, capture group, format); later rules override earlier ones.
        self._rules: list[tuple[re.Pattern[str], int, QTextCharFormat]] = [
            (re.compile(rf"\b(?:{_alternatives(_KEYWORDS)})\b"), 0, keyword_format),
            # Soft keywords, only when they start a block statement.
            (
                re.compile(r"^\s*(match|case)\b(?!\s*[=.,)\]:])(?=.*:\s*(?:#.*)?$)"),
                1,
                keyword_format,
            ),
            (
                re.compile(rf"(?<![\w.])(?:{_alternatives(_BUILTINS)})\b"),
                0,
                _make_format(THEME.syntax_builtin),
            ),
            (re.compile(r"\b(?:self|cls)\b"), 0, _make_format(THEME.syntax_self, italic=True)),
            (
                re.compile(rf"\b(?:{_alternatives(_CONSTANTS)})\b"),
                0,
                _make_format(THEME.syntax_constant),
            ),
            (_NUMBER, 0, _make_format(THEME.syntax_number)),
            (
                re.compile(r"\b(?:def|class)\s+([^\W\d]\w*)"),
                1,
                _make_format(THEME.syntax_definition),
            ),
            (re.compile(r"^\s*(@[\w.]+)"), 1, _make_format(THEME.syntax_decorator)),
        ]

    def highlightBlock(self, text: str) -> None:  # noqa: N802 (Qt override)
        self._offsets = _utf16_offsets(text)
        for pattern, group, fmt in self._rules:
            for match in pattern.finditer(text):
                self._apply(match.start(group), match.end(group), fmt)
        self._highlight_strings_and_comments(text)

    def _highlight_strings_and_comments(self, text: str) -> None:
        self.setCurrentBlockState(BlockState.NORMAL)
        position = 0

        previous = self.previousBlockState()
        if previous in (BlockState.TRIPLE_SINGLE, BlockState.TRIPLE_DOUBLE):
            delimiter = "'''" if previous == BlockState.TRIPLE_SINGLE else '"""'
            end = _find_closing(text, 0, delimiter)
            if end < 0:
                self._apply(0, len(text), self._string_format)
                self.setCurrentBlockState(previous)
                return
            self._apply(0, end, self._string_format)
            position = end

        while (match := _STRING_OR_COMMENT.search(text, position)) is not None:
            if match.group("comment"):
                self._apply(match.start(), len(text), self._comment_format)
                return
            quote = match.group("quote")
            end = _find_closing(text, match.end(), quote)
            if end < 0:
                # Unterminated: single-quoted strings end at the line end,
                # triple-quoted ones continue on the next line.
                self._apply(match.start(), len(text), self._string_format)
                if len(quote) == 3:
                    state = BlockState.TRIPLE_SINGLE if quote == "'''" else BlockState.TRIPLE_DOUBLE
                    self.setCurrentBlockState(state)
                return
            self._apply(match.start(), end, self._string_format)
            position = end

    def _apply(self, start: int, end: int, fmt: QTextCharFormat) -> None:
        if self._offsets is not None:
            start, end = self._offsets[start], self._offsets[end]
        if end > start:
            self.setFormat(start, end - start, fmt)
