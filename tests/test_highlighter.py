from __future__ import annotations

from collections.abc import Iterator

import pytest
from PySide6.QtGui import QColor, QTextDocument
from PySide6.QtWidgets import QApplication

from myvscode.highlighting.python_highlighter import PythonHighlighter
from myvscode.theme import THEME


class Highlighted:
    def __init__(self, code: str) -> None:
        self.document = QTextDocument()
        self.highlighter = PythonHighlighter(self.document)
        self.document.setPlainText(code)
        self.highlighter.rehighlight()

    def color(self, line: int, column: int) -> str | None:
        """Colour at a 0-based line and UTF-16 column, or ``None`` if unformatted."""
        block = self.document.findBlockByNumber(line)
        for fmt_range in block.layout().formats():
            if fmt_range.start <= column < fmt_range.start + fmt_range.length:
                return fmt_range.format.foreground().color().name()
        return None

    def color_of(self, line: int, word: str, occurrence: int = 0) -> str | None:
        text = self.document.findBlockByNumber(line).text()
        index = -1
        for _ in range(occurrence + 1):
            index = text.index(word, index + 1)
        return self.color(line, index)


def name(color: str) -> str:
    return QColor(color).name()


@pytest.fixture(autouse=True)
def _app(qapp: QApplication) -> Iterator[None]:
    yield


def test_keywords_definitions_and_builtins() -> None:
    h = Highlighted("def greet(name):\n    return print(len(name))")
    assert h.color_of(0, "def") == name(THEME.syntax_keyword)
    assert h.color_of(0, "greet") == name(THEME.syntax_definition)
    assert h.color_of(1, "return") == name(THEME.syntax_keyword)
    assert h.color_of(1, "print") == name(THEME.syntax_builtin)
    assert h.color_of(1, "len") == name(THEME.syntax_builtin)
    assert h.color_of(0, "name") is None


def test_attribute_named_like_builtin_is_plain() -> None:
    h = Highlighted("obj.print()")
    assert h.color_of(0, "print") is None


def test_hash_inside_string_is_not_a_comment() -> None:
    h = Highlighted('x = "a # b"  # real comment')
    assert h.color_of(0, "#", 0) == name(THEME.syntax_string)
    assert h.color_of(0, "#", 1) == name(THEME.syntax_comment)
    assert h.color_of(0, "real") == name(THEME.syntax_comment)


def test_keyword_inside_string_or_comment_is_not_highlighted() -> None:
    h = Highlighted("s = 'if else'  # return")
    assert h.color_of(0, "if") == name(THEME.syntax_string)
    assert h.color_of(0, "return") == name(THEME.syntax_comment)


def test_multiline_triple_quoted_string() -> None:
    h = Highlighted('x = """first\nimport os\nend"""\nimport sys')
    assert h.color_of(0, "first") == name(THEME.syntax_string)
    assert h.color_of(1, "import") == name(THEME.syntax_string)
    assert h.color_of(2, "end") == name(THEME.syntax_string)
    assert h.color_of(3, "import") == name(THEME.syntax_keyword)


def test_string_prefixes() -> None:
    h = Highlighted("a = f'{x}'\nb = rb\"raw\"")
    assert h.color_of(0, "f'") == name(THEME.syntax_string)
    assert h.color_of(1, "rb") == name(THEME.syntax_string)


def test_numbers() -> None:
    h = Highlighted("v = 0x1F + 1_000 + 1e-3 + 2j + 3.5\nname2 = x.y5")
    for literal in ("0x1F", "1_000", "1e-3", "2j", "3.5"):
        assert h.color_of(0, literal) == name(THEME.syntax_number), literal
    assert h.color_of(1, "2") is None
    assert h.color_of(1, "5") is None


def test_decorator_constants_and_self() -> None:
    h = Highlighted("@app.route('/')\ndef f(self):\n    return None")
    assert h.color_of(0, "@app.route") == name(THEME.syntax_decorator)
    assert h.color_of(1, "self") == name(THEME.syntax_self)
    assert h.color_of(2, "None") == name(THEME.syntax_constant)


def test_soft_keywords_only_as_statements() -> None:
    h = Highlighted("match command:\n    case 1:\n        pass\nmatch = 5")
    assert h.color_of(0, "match") == name(THEME.syntax_keyword)
    assert h.color_of(1, "case") == name(THEME.syntax_keyword)
    assert h.color_of(3, "match") is None


def test_positions_after_emoji_use_utf16_offsets() -> None:
    h = Highlighted('x = "😀"; import os')
    text = h.document.findBlockByNumber(0).text()
    column = len(text[: text.index("import")].encode("utf-16-le")) // 2
    assert h.color(0, column) == name(THEME.syntax_keyword)
