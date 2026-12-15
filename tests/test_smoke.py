"""End-to-end checks of the main window on Qt's offscreen platform."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from pytestqt.qtbot import QtBot

from myvscode.editor.code_editor import CodeEditor
from myvscode.settings import Settings
from myvscode.ui.editor_tabs import EditorTab, SaveChoice
from myvscode.ui.main_window import MainWindow

TIMEOUT_MS = 15000


@pytest.fixture
def window(qtbot: QtBot, settings: Settings) -> Iterator[MainWindow]:
    settings.interpreter = sys.executable
    win = MainWindow(settings)
    win.show()
    yield win
    # Closed here rather than by qtbot.addWidget(): unsaved changes must be dropped
    # first, otherwise closing would open a real (blocking) dialog.
    for tab in win.tabs.editors():
        tab.document().setModified(False)
    win.runner.shutdown()
    win.close()
    win.deleteLater()
    qtbot.wait(10)


def current(window: MainWindow) -> EditorTab:
    tab = window.tabs.current_editor()
    assert tab is not None
    return tab


def type_text(editor: CodeEditor, text: str) -> None:
    for line_number, line in enumerate(text.split("\n")):
        if line_number:
            QTest.keyClick(editor, Qt.Key.Key_Return)
        QTest.keyClicks(editor, line)


# --- Editor behaviour through real key events -------------------------------------------


def test_typing_python_uses_smart_indent_and_pairs(window: MainWindow) -> None:
    editor = current(window)
    type_text(editor, 'def greet(name):\nprint("Hi", name)\nreturn name')
    QTest.keyClick(editor, Qt.Key.Key_Return)
    QTest.keyClicks(editor, "x = [1, 2]")
    assert editor.toPlainText() == (
        'def greet(name):\n    print("Hi", name)\n    return name\nx = [1, 2]'
    )


def test_tab_shift_tab_and_backspace(window: MainWindow) -> None:
    editor = current(window)
    QTest.keyClick(editor, Qt.Key.Key_Tab)
    QTest.keyClicks(editor, "x")
    assert editor.toPlainText() == "    x"
    QTest.keyClick(editor, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    assert editor.toPlainText() == "x"
    editor.setPlainText("        ")
    editor.moveCursor(QTextCursor.MoveOperation.End)
    QTest.keyClick(editor, Qt.Key.Key_Backspace)
    assert editor.toPlainText() == "    "


def test_tab_indents_multi_line_selection(window: MainWindow) -> None:
    editor = current(window)
    editor.setPlainText("a = 1\nb = 2\nc = 3")
    cursor = editor.textCursor()
    cursor.setPosition(0)
    cursor.setPosition(len("a = 1\nb"), QTextCursor.MoveMode.KeepAnchor)
    editor.setTextCursor(cursor)
    QTest.keyClick(editor, Qt.Key.Key_Tab)
    assert editor.toPlainText() == "    a = 1\n    b = 2\nc = 3"
    QTest.keyClick(editor, Qt.Key.Key_Backtab, Qt.KeyboardModifier.ShiftModifier)
    assert editor.toPlainText() == "a = 1\nb = 2\nc = 3"


def test_typing_bracket_wraps_selection(window: MainWindow) -> None:
    editor = current(window)
    editor.setPlainText("a + b")
    editor.selectAll()
    QTest.keyClicks(editor, "(")
    assert editor.toPlainText() == "(a + b)"
    assert editor.textCursor().selectedText() == "a + b"


def test_toggle_comment_action_and_undo(window: MainWindow) -> None:
    editor = current(window)
    editor.setPlainText("x = 1\ny = 2")
    editor.selectAll()
    window.comment_action.trigger()
    assert editor.toPlainText() == "# x = 1\n# y = 2"
    window.comment_action.trigger()
    assert editor.toPlainText() == "x = 1\ny = 2"
    editor.undo()
    assert editor.toPlainText() == "# x = 1\n# y = 2"


def test_status_bar_follows_cursor(window: MainWindow) -> None:
    editor = current(window)
    type_text(editor, "abc\nde")
    assert window.status.text_of("position") == "Ln 2, Col 3"
    assert window.status.text_of("encoding") == "UTF-8"
    assert window.status.text_of("interpreter").startswith("Python 3.")


# --- Files and tabs ---------------------------------------------------------------------


def test_save_open_and_reuse_untitled_tab(
    window: MainWindow, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "saved.py"
    editor = current(window)
    editor.setPlainText("print('saved')\n")
    monkeypatch.setattr(window.tabs, "_ask_save_path", lambda _tab: target)
    window.save_action.trigger()
    assert target.read_text(encoding="utf-8") == "print('saved')\n"
    assert not editor.is_modified()
    assert window.windowTitle().startswith("saved.py")

    other = tmp_path / "other.py"
    other.write_bytes(b"x = 1\r\ny = 2\r\n")
    window.new_action.trigger()  # empty untitled tab gets replaced by the opened file
    assert window.tabs.count() == 2
    window.tabs.open_path(other)
    assert window.tabs.count() == 2
    opened = current(window)
    assert opened.toPlainText() == "x = 1\ny = 2\n"
    assert window.status.text_of("newline") == "CRLF"

    # Opening an already open file switches to its tab.
    window.tabs.setCurrentIndex(0)
    assert window.tabs.open_path(other) is opened
    assert window.tabs.currentWidget() is opened

    # Line endings survive a save.
    opened.moveCursor(QTextCursor.MoveOperation.End)
    QTest.keyClicks(opened, "z = 3")
    window.save_action.trigger()
    assert other.read_bytes() == b"x = 1\r\ny = 2\r\nz = 3"


def test_modified_tab_shows_marker(window: MainWindow) -> None:
    editor = current(window)
    QTest.keyClicks(editor, "x")
    assert window.tabs.tabText(window.tabs.currentIndex()).endswith("●")
    assert window.isWindowModified()


def test_close_tab_asks_about_unsaved_changes(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor = current(window)
    QTest.keyClicks(editor, "x = 1")

    monkeypatch.setattr(window.tabs, "_ask_save_changes", lambda _tab: SaveChoice.CANCEL)
    window.close_tab_action.trigger()
    assert current(window) is editor

    monkeypatch.setattr(window.tabs, "_ask_save_changes", lambda _tab: SaveChoice.DISCARD)
    window.close_tab_action.trigger()
    assert window.tabs.count() == 1  # a fresh untitled tab replaces the last one
    assert current(window) is not editor


def test_closing_window_can_be_cancelled(
    window: MainWindow, monkeypatch: pytest.MonkeyPatch
) -> None:
    QTest.keyClicks(current(window), "x = 1")
    monkeypatch.setattr(window.tabs, "_ask_save_changes", lambda _tab: SaveChoice.CANCEL)
    assert not window.close()
    assert window.isVisible()


def test_tab_navigation(window: MainWindow) -> None:
    window.new_action.trigger()
    window.new_action.trigger()
    assert window.tabs.currentIndex() == 2
    window.next_tab_action.trigger()
    assert window.tabs.currentIndex() == 0
    window.previous_tab_action.trigger()
    assert window.tabs.currentIndex() == 2


# --- Running ----------------------------------------------------------------------------


def test_run_script_with_input(
    window: MainWindow, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor = current(window)
    type_text(editor, 'name = input("Name: ")\nif name:\nprint("Hello,", name)')
    script = tmp_path / "hello.py"
    monkeypatch.setattr(window.tabs, "_ask_save_path", lambda _tab: script)

    with qtbot.waitSignal(window.runner.finished, timeout=TIMEOUT_MS) as blocker:
        window.run_action.trigger()  # saves the untitled tab first
        assert script.exists()
        assert not window.run_action.isEnabled()
        assert window.stop_action.isEnabled()
        qtbot.waitUntil(lambda: "Name: " in window.output_panel.text(), timeout=TIMEOUT_MS)
        line = window.output_panel.input_line
        assert line.isEnabled()
        QTest.keyClicks(line, "World")
        QTest.keyClick(line, Qt.Key.Key_Return)

    assert blocker.args[0] == 0
    text = window.output_panel.text()
    assert "Running hello.py" in text
    assert "Name: World\nHello, World\n" in text
    assert "[Process exited with code 0" in text
    assert window.run_action.isEnabled()
    assert not window.stop_action.isEnabled()
    assert not window.output_panel.input_line.isEnabled()


def test_run_shows_errors_and_stop(
    window: MainWindow, qtbot: QtBot, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    editor = current(window)
    editor.setPlainText("import time\nprint('tick', flush=True)\ntime.sleep(60)\n")
    monkeypatch.setattr(window.tabs, "_ask_save_path", lambda _tab: tmp_path / "loop.py")
    with qtbot.waitSignal(window.runner.finished, timeout=TIMEOUT_MS):
        window.run_action.trigger()
        qtbot.waitUntil(lambda: "tick" in window.output_panel.text(), timeout=TIMEOUT_MS)
        window.stop_action.trigger()
    assert "[Process stopped" in window.output_panel.text()

    editor.selectAll()
    editor.insertPlainText("raise ValueError('boom')\n")  # a user edit: marks the tab modified
    with qtbot.waitSignal(window.runner.finished, timeout=TIMEOUT_MS) as blocker:
        window.run_action.trigger()
    assert blocker.args[0] == 1
    text = window.output_panel.text()
    assert "ValueError: boom" in text
    assert "[Process exited with code 1" in text


def test_cancelled_save_does_not_run(window: MainWindow, monkeypatch: pytest.MonkeyPatch) -> None:
    current(window).setPlainText("print(1)")
    monkeypatch.setattr(window.tabs, "_ask_save_path", lambda _tab: None)
    window.run_action.trigger()
    assert not window.runner.is_running()
