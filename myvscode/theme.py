"""Colour palette and fonts shared by the UI and the syntax highlighter."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtGui import QFont, QFontDatabase

EDITOR_FONT_FAMILIES: tuple[str, ...] = (
    "JetBrains Mono",
    "Cascadia Code",
    "Cascadia Mono",
    "Consolas",
    "DejaVu Sans Mono",
    "Menlo",
    "Monaco",
)
EDITOR_FONT_SIZE = 11
CONSOLE_FONT_SIZE = 10


@dataclass(frozen=True)
class Theme:
    """Dark colour scheme. All colours are ``#rrggbb`` strings."""

    # Surfaces
    window: str = "#1b1d23"
    editor_background: str = "#1f2229"
    gutter_background: str = "#1f2229"
    panel_background: str = "#17191e"
    current_line: str = "#262a33"
    selection: str = "#34465e"
    border: str = "#2c3039"
    hover: str = "#2a2e38"
    scrollbar: str = "#3a3f4b"
    scrollbar_hover: str = "#4a5060"

    # Text
    text: str = "#d6d9df"
    text_muted: str = "#8a919e"
    text_disabled: str = "#4f5562"
    line_number: str = "#4b5263"
    line_number_active: str = "#c8ccd4"
    accent: str = "#4d9bf7"
    run: str = "#3fb27f"
    stop: str = "#e05561"

    # Syntax
    syntax_keyword: str = "#c792ea"
    syntax_constant: str = "#f78c6c"
    syntax_builtin: str = "#5fc8d6"
    syntax_string: str = "#a5d38a"
    syntax_comment: str = "#6a7385"
    syntax_number: str = "#f78c6c"
    syntax_decorator: str = "#ffcb6b"
    syntax_definition: str = "#82aaff"
    syntax_self: str = "#f07178"

    # Console
    console_stdout: str = "#d6d9df"
    console_stderr: str = "#ff6b6b"
    console_stdin: str = "#5fc8d6"
    console_info: str = "#8a919e"
    console_success: str = "#7fd4a0"


THEME = Theme()


def editor_font(point_size: int = EDITOR_FONT_SIZE) -> QFont:
    """Return the first installed monospace font from :data:`EDITOR_FONT_FAMILIES`.

    Falls back to the system's fixed-width font. Needs a running ``QGuiApplication``.
    """
    available = set(QFontDatabase.families())
    for family in EDITOR_FONT_FAMILIES:
        if family in available:
            font = QFont(family, point_size)
            break
    else:
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        font.setPointSize(point_size)
    font.setStyleHint(QFont.StyleHint.Monospace)
    font.setFixedPitch(True)
    return font
