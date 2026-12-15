"""Dark theme: a QPalette plus a Qt style sheet built from :data:`THEME`."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from myvscode.theme import THEME, Theme

RESOURCES = Path(__file__).resolve().parent.parent / "resources"


def _resource_url(name: str) -> str:
    return (RESOURCES / name).as_posix()


def build_palette(theme: Theme = THEME) -> QPalette:
    palette = QPalette()
    role = QPalette.ColorRole
    colors = {
        role.Window: theme.window,
        role.WindowText: theme.text,
        role.Base: theme.editor_background,
        role.AlternateBase: theme.panel_background,
        role.ToolTipBase: theme.panel_background,
        role.ToolTipText: theme.text,
        role.Text: theme.text,
        role.Button: theme.hover,
        role.ButtonText: theme.text,
        role.BrightText: "#ffffff",
        role.Highlight: theme.selection,
        role.HighlightedText: theme.text,
        role.Link: theme.accent,
        role.PlaceholderText: theme.text_muted,
    }
    for color_role, color in colors.items():
        palette.setColor(color_role, QColor(color))
    for color_role in (role.Text, role.ButtonText, role.WindowText):
        palette.setColor(QPalette.ColorGroup.Disabled, color_role, QColor(theme.text_disabled))
    return palette


def build_stylesheet(t: Theme = THEME) -> str:
    close_icon = _resource_url("close.svg")
    close_hover_icon = _resource_url("close-hover.svg")
    return f"""
QMainWindow, QDialog {{ background: {t.window}; }}
QWidget {{ color: {t.text}; }}

QMenuBar {{ background: {t.window}; border-bottom: 1px solid {t.border}; padding: 2px; }}
QMenuBar::item {{ padding: 4px 10px; background: transparent; border-radius: 4px; }}
QMenuBar::item:selected {{ background: {t.hover}; }}
QMenu {{ background: {t.panel_background}; border: 1px solid {t.border}; padding: 4px; }}
QMenu::item {{ padding: 5px 28px 5px 20px; border-radius: 4px; }}
QMenu::item:selected {{ background: {t.selection}; }}
QMenu::item:disabled {{ color: {t.text_disabled}; }}
QMenu::separator {{ height: 1px; background: {t.border}; margin: 4px 8px; }}

QToolBar {{
    background: {t.window}; border: none; border-bottom: 1px solid {t.border};
    spacing: 2px; padding: 3px 6px;
}}
QToolButton {{
    background: transparent; border: 1px solid transparent; border-radius: 5px;
    padding: 4px 10px;
}}
QToolButton:hover {{ background: {t.hover}; }}
QToolButton:pressed {{ background: {t.selection}; }}
QToolButton:disabled {{ color: {t.text_disabled}; }}
QToolButton#runButton {{ color: {t.run}; font-weight: 600; }}
QToolButton#stopButton {{ color: {t.stop}; font-weight: 600; }}
QToolButton#runButton:disabled, QToolButton#stopButton:disabled {{ color: {t.text_disabled}; }}

QTabWidget::pane {{ border: none; }}
QTabBar {{ background: {t.window}; qproperty-drawBase: 0; }}
QTabBar::tab {{
    background: {t.window}; color: {t.text_muted}; padding: 7px 14px;
    border: none; border-right: 1px solid {t.border}; border-top: 2px solid transparent;
}}
QTabBar::tab:selected {{
    background: {t.editor_background}; color: {t.text}; border-top: 2px solid {t.accent};
}}
QTabBar::tab:hover:!selected {{ background: {t.hover}; color: {t.text}; }}
QTabBar::close-button {{
    image: url("{close_icon}"); subcontrol-position: right; border-radius: 3px; margin: 1px;
}}
QTabBar::close-button:hover {{ image: url("{close_hover_icon}"); background: {t.hover}; }}

QPlainTextEdit {{
    background: {t.editor_background}; border: none;
    selection-background-color: {t.selection};
}}
QPlainTextEdit#console {{ background: {t.panel_background}; padding: 4px 6px; }}

QLineEdit, QComboBox {{
    background: {t.editor_background}; border: 1px solid {t.border}; border-radius: 4px;
    padding: 4px 6px; selection-background-color: {t.selection};
}}
QLineEdit:focus, QComboBox:focus {{ border-color: {t.accent}; }}
QLineEdit:disabled {{ color: {t.text_disabled}; background: {t.panel_background}; }}
QLineEdit#consoleInput {{ border: none; border-radius: 0; background: {t.panel_background}; }}
QComboBox QAbstractItemView {{
    background: {t.panel_background}; border: 1px solid {t.border};
    selection-background-color: {t.selection};
}}

QPushButton {{
    background: {t.hover}; border: 1px solid {t.border}; border-radius: 4px; padding: 5px 14px;
}}
QPushButton:hover {{ background: {t.selection}; }}
QPushButton:default {{ border-color: {t.accent}; }}

QStatusBar {{
    background: {t.panel_background}; color: {t.text_muted};
    border-top: 1px solid {t.border};
}}
QStatusBar::item {{ border: none; }}
QStatusBar QLabel, QStatusBar QToolButton {{ color: {t.text_muted}; padding: 1px 8px; }}
QStatusBar QToolButton:hover {{ color: {t.text}; }}

QSplitter::handle {{ background: {t.border}; }}
QSplitter::handle:vertical {{ height: 3px; }}

QWidget#outputHeader {{ background: {t.window}; border-top: 1px solid {t.border}; }}
QLabel#outputTitle {{ color: {t.text_muted}; font-weight: 600; letter-spacing: 1px; }}
QWidget#consoleInputRow {{ background: {t.panel_background}; border-top: 1px solid {t.border}; }}
QLabel#consolePrompt {{ color: {t.console_stdin}; font-weight: 600; padding-left: 8px; }}

QScrollBar:vertical {{ background: transparent; width: 12px; margin: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 0; }}
QScrollBar::handle:vertical {{
    background: {t.scrollbar}; min-height: 30px; border-radius: 4px; margin: 2px;
}}
QScrollBar::handle:horizontal {{
    background: {t.scrollbar}; min-width: 30px; border-radius: 4px; margin: 2px;
}}
QScrollBar::handle:hover {{ background: {t.scrollbar_hover}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: none; }}

QToolTip {{
    background: {t.panel_background}; color: {t.text}; border: 1px solid {t.border}; padding: 4px;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    app.setPalette(build_palette())
    app.setStyleSheet(build_stylesheet())
