"""Pure, Qt-free helpers implementing Python-aware editing behaviour.

Everything here works on plain strings, so it can be unit-tested without a GUI.
Positions and lengths are counted in Python characters (code points); the editor
widget converts them to Qt's UTF-16 positions where needed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

INDENT_WIDTH = 4
INDENT = " " * INDENT_WIDTH

BRACKET_PAIRS: dict[str, str] = {"(": ")", "[": "]", "{": "}"}
QUOTE_CHARS = frozenset({'"', "'"})
CLOSING_BRACKETS = frozenset(BRACKET_PAIRS.values())
ALL_PAIRS: dict[str, str] = {**BRACKET_PAIRS, '"': '"', "'": "'"}
OPENING_CHARS = frozenset(ALL_PAIRS)
AUTO_PAIR_CHARS = OPENING_CHARS | CLOSING_BRACKETS

DEDENT_KEYWORDS = frozenset({"return", "pass", "break", "continue", "raise"})
STRING_PREFIXES = frozenset({"r", "u", "f", "b", "t", "rb", "br", "fr", "rf", "tr", "rt"})

# An opening bracket or quote is only auto-closed when followed by one of these
# characters (or the end of the line), so typing in front of a word stays plain.
_AUTO_CLOSE_BEFORE = frozenset(" \t)]}:;,.=")

_FIRST_WORD = re.compile(r"\s*([^\W\d]\w*)")
_TRAILING_WORD = re.compile(r"([^\W\d]\w*)$")


@dataclass(frozen=True)
class Edit:
    """A text change described relative to the cursor.

    First ``delete_before`` characters before and ``delete_after`` characters after
    the cursor are removed, then ``text`` is inserted and the cursor is placed
    ``cursor_offset`` characters after the start of the inserted text. An edit with
    no text and no deletions only moves the cursor.
    """

    text: str = ""
    cursor_offset: int = 0
    delete_before: int = 0
    delete_after: int = 0


# --- Unicode helpers --------------------------------------------------------------


def utf16_len(text: str) -> int:
    """Length of ``text`` in UTF-16 code units (the unit Qt uses for positions)."""
    return len(text.encode("utf-16-le")) // 2


def split_at_utf16(text: str, offset: int) -> tuple[str, str]:
    """Split ``text`` at a UTF-16 ``offset`` as reported by Qt."""
    if text.isascii():
        return text[:offset], text[offset:]
    units = 0
    for index, char in enumerate(text):
        if units >= offset:
            return text[:index], text[index:]
        units += 2 if ord(char) > 0xFFFF else 1
    return text, ""


# --- Indentation ------------------------------------------------------------------


def leading_whitespace(line: str) -> str:
    return line[: len(line) - len(line.lstrip(" \t"))]


def strip_comment(line: str) -> str:
    """Return ``line`` without a trailing ``#`` comment (``#`` in strings is kept)."""
    quote: str | None = None
    index = 0
    while index < len(line):
        char = line[index]
        if quote is not None:
            if char == "\\":
                index += 2
                continue
            if line.startswith(quote, index):
                index += len(quote)
                quote = None
                continue
        elif char == "#":
            return line[:index]
        elif char in QUOTE_CHARS:
            quote = char * 3 if line.startswith(char * 3, index) else char
            index += len(quote)
            continue
        index += 1
    return line


def remove_indent_level(indent: str) -> str:
    """Remove one indentation level, snapping to the previous multiple of four."""
    if indent.endswith("\t"):
        return indent[:-1]
    spaces = len(indent) - len(indent.rstrip(" "))
    remove = spaces % INDENT_WIDTH or min(spaces, INDENT_WIDTH)
    return indent[: len(indent) - remove]


def indent_for_new_line(line: str) -> str:
    """Indentation for the line that follows ``line`` (the text before the cursor)."""
    indent = leading_whitespace(line)
    code = strip_comment(line).rstrip()
    if not code.strip():
        return indent
    if code.endswith(":") or code[-1] in BRACKET_PAIRS:
        return indent + INDENT
    match = _FIRST_WORD.match(code)
    if match and match.group(1) in DEDENT_KEYWORDS:
        return remove_indent_level(indent)
    return indent


def spaces_for_tab(column: int) -> str:
    """Spaces that move a cursor at 0-based ``column`` to the next tab stop."""
    return " " * (INDENT_WIDTH - column % INDENT_WIDTH)


# --- Key handlers -----------------------------------------------------------------


def on_enter(before: str, after: str) -> Edit:
    """Smart newline. ``before``/``after`` are the parts of the line around the cursor."""
    # A line holding only whitespace is cleared instead of keeping trailing spaces.
    delete_before = len(before) if not before.strip() else 0
    indent = indent_for_new_line(before)
    rest = after.lstrip(" \t")
    delete_after = len(after) - len(rest)

    code = before.rstrip()
    if code and code[-1] in BRACKET_PAIRS and rest.startswith(BRACKET_PAIRS[code[-1]]):
        # Cursor between a bracket pair: put the closing bracket on its own line.
        text = "\n" + indent + "\n" + leading_whitespace(before)
        return Edit(text, 1 + len(indent), delete_before, delete_after)

    text = "\n" + indent
    return Edit(text, len(text), delete_before, delete_after)


def on_backspace(before: str, after: str) -> Edit | None:
    """Backspace inside an empty pair or inside indentation. ``None`` = default."""
    if before and after and ALL_PAIRS.get(before[-1]) == after[0]:
        return Edit(delete_before=1, delete_after=1)
    if before and not before.strip(" "):
        return Edit(delete_before=len(before) % INDENT_WIDTH or INDENT_WIDTH)
    return None


def on_character(char: str, before: str, after: str) -> Edit | None:
    """Auto-pairing for brackets and quotes. ``None`` means "insert normally"."""
    next_char = after[:1]

    # Step over a closing bracket or quote that is already there.
    if (char in CLOSING_BRACKETS or char in QUOTE_CHARS) and next_char == char:
        return Edit(cursor_offset=1)
    if char in CLOSING_BRACKETS:
        return None

    if char in BRACKET_PAIRS:
        if next_char and next_char not in _AUTO_CLOSE_BEFORE:
            return None
        return Edit(char + BRACKET_PAIRS[char], 1)

    # Quotes. A third quote after an empty string opens a triple-quoted string.
    if before.endswith(char * 2) and not before.endswith(char * 3):
        return Edit(char * 4, 1)
    if next_char and next_char not in _AUTO_CLOSE_BEFORE:
        return None
    previous = before[-1:]
    if previous == char:
        return None
    if previous and (previous.isalnum() or previous == "_"):
        match = _TRAILING_WORD.search(before)
        if match is None or match.group(1).lower() not in STRING_PREFIXES:
            return None
    return Edit(char * 2, 1)


def wrap_selection(char: str, selected: str) -> str:
    """Surround ``selected`` with the pair opened by ``char``."""
    return char + selected + ALL_PAIRS[char]


# --- Line transformations ---------------------------------------------------------


def indent_lines(lines: list[str]) -> list[str]:
    return [INDENT + line if line.strip() else line for line in lines]


def dedent_line(line: str) -> str:
    indent = leading_whitespace(line)
    return remove_indent_level(indent) + line[len(indent) :]


def dedent_lines(lines: list[str]) -> list[str]:
    return [dedent_line(line) for line in lines]


def toggle_comment(lines: list[str]) -> list[str]:
    """Comment out the lines, or uncomment them when they are all commented."""
    code_lines = [line for line in lines if line.strip()]
    if not code_lines:
        return [lines[0] + "# "] if len(lines) == 1 else list(lines)
    if all(line.lstrip().startswith("#") for line in code_lines):
        return [_uncomment(line) for line in lines]
    column = min(len(leading_whitespace(line)) for line in code_lines)
    return [line[:column] + "# " + line[column:] if line.strip() else line for line in lines]


def _uncomment(line: str) -> str:
    if not line.strip():
        return line
    indent = leading_whitespace(line)
    rest = line[len(indent) + 1 :]
    if rest.startswith(" "):
        rest = rest[1:]
    return indent + rest
