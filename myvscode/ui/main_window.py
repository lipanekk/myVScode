"""Main window: menus, toolbar, editor tabs, output console and status bar."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import PySide6
from PySide6.QtCore import QKeyCombination, Qt, qVersion
from PySide6.QtGui import QAction, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QSplitter,
    QToolBar,
    QWidget,
)

from myvscode import APP_NAME, __version__
from myvscode.runner.interpreter import InterpreterInfo, find_default_interpreter, probe_interpreter
from myvscode.runner.script_runner import ScriptRunner
from myvscode.settings import Settings
from myvscode.ui.editor_tabs import EditorTab, EditorTabs
from myvscode.ui.interpreter_dialog import InterpreterDialog
from myvscode.ui.output_panel import OutputKind, OutputPanel
from myvscode.ui.status_bar import StatusBar

ShortcutSpec = QKeySequence | QKeySequence.StandardKey | str | Sequence[QKeySequence | str]

_CTRL = Qt.KeyboardModifier.ControlModifier
_SHIFT = Qt.KeyboardModifier.ShiftModifier
_KEYPAD = Qt.KeyboardModifier.KeypadModifier


class MainWindow(QMainWindow):
    def __init__(self, settings: Settings | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings or Settings()
        self._interpreter: InterpreterInfo | None = None

        self._tabs = EditorTabs(self._settings)
        self._output = OutputPanel()
        self._runner = ScriptRunner(self)
        self._status = StatusBar()

        self._splitter = QSplitter(Qt.Orientation.Vertical)
        self._splitter.addWidget(self._tabs)
        self._splitter.addWidget(self._output)
        self._splitter.setStretchFactor(0, 3)
        self._splitter.setStretchFactor(1, 1)
        self._splitter.setCollapsible(0, False)
        self._splitter.setSizes([540, 220])
        self.setCentralWidget(self._splitter)
        self.setStatusBar(self._status)

        self._create_actions()
        self._create_menus()
        self._create_toolbar()
        self._output.add_header_actions([self.run_action, self.stop_action, self.clear_action])
        self._connect_signals()

        self.resize(1100, 760)
        self._restore_window_state()
        self._init_interpreter()
        self._tabs.new_file()
        self._set_running(False)

    # --- Public accessors (used by tests and app.py) ------------------------------------

    @property
    def tabs(self) -> EditorTabs:
        return self._tabs

    @property
    def output_panel(self) -> OutputPanel:
        return self._output

    @property
    def runner(self) -> ScriptRunner:
        return self._runner

    @property
    def status(self) -> StatusBar:
        return self._status

    @property
    def interpreter(self) -> InterpreterInfo | None:
        return self._interpreter

    def open_files(self, paths: Sequence[Path]) -> None:
        self._tabs.open_files(paths)

    # --- Setup ---------------------------------------------------------------------

    def _action(
        self,
        text: str,
        slot: Callable[[], object],
        shortcut: ShortcutSpec | None = None,
        name: str = "",
    ) -> QAction:
        action = QAction(text, self)
        if name:
            action.setObjectName(name)
        if isinstance(shortcut, QKeySequence.StandardKey):
            action.setShortcuts(shortcut)  # platform-specific, may be several keys
        elif isinstance(shortcut, (QKeySequence, str)):
            action.setShortcut(QKeySequence(shortcut))
        elif shortcut is not None:
            action.setShortcuts([QKeySequence(item) for item in shortcut])
        action.triggered.connect(lambda _checked=False: slot())
        self.addAction(action)
        return action

    def _create_actions(self) -> None:
        tabs = self._tabs
        keys = QKeySequence.StandardKey

        self.new_action = self._action("&New", tabs.new_file, keys.New, "new")
        self.open_action = self._action("&Open…", tabs.open_dialog, keys.Open, "open")
        self.save_action = self._action("&Save", tabs.save, keys.Save, "save")
        self.save_as_action = self._action("Save &As…", tabs.save_as, "Ctrl+Shift+S")
        self.close_tab_action = self._action("&Close Tab", tabs.close_current, "Ctrl+W")
        self.quit_action = self._action("E&xit", self.close, "Ctrl+Q")

        self.undo_action = self._action("&Undo", lambda: self._edit_target().undo(), keys.Undo)
        self.redo_action = self._action("&Redo", lambda: self._edit_target().redo(), keys.Redo)
        self.cut_action = self._action("Cu&t", lambda: self._edit_target().cut(), keys.Cut)
        self.copy_action = self._action("&Copy", lambda: self._edit_target().copy(), keys.Copy)
        self.paste_action = self._action("&Paste", lambda: self._edit_target().paste(), keys.Paste)
        self.select_all_action = self._action(
            "Select &All", lambda: self._edit_target().selectAll(), keys.SelectAll
        )
        self.comment_action = self._action(
            "Toggle &Comment",
            lambda: self._with_editor(EditorTab.toggle_comment),
            [
                QKeySequence("Ctrl+/"),
                QKeySequence(QKeyCombination(_CTRL | _KEYPAD, Qt.Key.Key_Slash)),
            ],
        )
        # Tab / Shift+Tab are handled by the editor itself; the menu only shows them.
        self.indent_action = self._action(
            "&Indent\tTab", lambda: self._with_editor(EditorTab.indent_selection)
        )
        self.dedent_action = self._action(
            "&Dedent\tShift+Tab", lambda: self._with_editor(EditorTab.dedent_selection)
        )

        self.next_tab_action = self._action("&Next Tab", tabs.next_tab, ["Ctrl+Tab", "Ctrl+PgDown"])
        self.previous_tab_action = self._action(
            "&Previous Tab",
            tabs.previous_tab,
            [
                QKeySequence("Ctrl+Shift+Tab"),
                QKeySequence(QKeyCombination(_CTRL | _SHIFT, Qt.Key.Key_Backtab)),
                QKeySequence("Ctrl+PgUp"),
            ],
        )

        self.run_action = self._action("▶  Run", self.run_script, "F5", "run")
        self.run_action.setToolTip("Run the current script (F5)")
        self.stop_action = self._action("■  Stop", self.stop_script, "Shift+F5", "stop")
        self.stop_action.setToolTip("Stop the running script (Shift+F5)")
        self.clear_action = self._action("Clear", self._output.clear, "Ctrl+L", "clear")
        self.clear_action.setToolTip("Clear the output (Ctrl+L)")
        self.interpreter_action = self._action("Select &Interpreter…", self.select_interpreter)

        self.about_action = self._action(f"&About {APP_NAME}", self._show_about)

    def _create_menus(self) -> None:
        menu_bar = self.menuBar()

        file_menu = menu_bar.addMenu("&File")
        file_menu.addActions([self.new_action, self.open_action])
        file_menu.addSeparator()
        file_menu.addActions([self.save_action, self.save_as_action])
        file_menu.addSeparator()
        file_menu.addActions([self.close_tab_action, self.quit_action])

        edit_menu = menu_bar.addMenu("&Edit")
        edit_menu.addActions([self.undo_action, self.redo_action])
        edit_menu.addSeparator()
        edit_menu.addActions(
            [self.cut_action, self.copy_action, self.paste_action, self.select_all_action]
        )
        edit_menu.addSeparator()
        edit_menu.addActions([self.comment_action, self.indent_action, self.dedent_action])

        view_menu = menu_bar.addMenu("&View")
        view_menu.addActions([self.next_tab_action, self.previous_tab_action])

        run_menu = menu_bar.addMenu("&Run")
        run_menu.addActions([self.run_action, self.stop_action, self.clear_action])
        run_menu.addSeparator()
        run_menu.addAction(self.interpreter_action)

        help_menu = menu_bar.addMenu("&Help")
        help_menu.addAction(self.about_action)

    def _create_toolbar(self) -> None:
        toolbar = QToolBar("Main")
        toolbar.setObjectName("mainToolbar")
        toolbar.setMovable(False)
        toolbar.addActions([self.new_action, self.open_action, self.save_action])
        toolbar.addSeparator()
        toolbar.addActions([self.run_action, self.stop_action])
        for action in (self.run_action, self.stop_action):
            button = toolbar.widgetForAction(action)
            if button is not None:
                button.setObjectName(f"{action.objectName()}Button")
        self.addToolBar(toolbar)

    def _connect_signals(self) -> None:
        self._tabs.current_tab_changed.connect(self._on_current_tab_changed)
        self._tabs.cursor_position_changed.connect(self._status.set_cursor_position)
        self._tabs.modification_changed.connect(self.setWindowModified)
        self._tabs.file_info_changed.connect(self._refresh_current_tab_info)
        self._tabs.status_message.connect(lambda message: self._status.showMessage(message, 4000))

        self._runner.output.connect(self._on_script_output)
        self._runner.finished.connect(self._on_script_finished)
        self._runner.error.connect(self._on_script_error)
        self._output.input_submitted.connect(self._send_input)
        self._status.interpreter_button.clicked.connect(self.select_interpreter)

    # --- Running scripts -------------------------------------------------------------

    def run_script(self) -> None:
        if self._runner.is_running():
            return
        tab = self._tabs.current_editor()
        if tab is None:
            return
        if self._interpreter is None:
            self._status.showMessage("Select a Python interpreter first.", 5000)
            self.select_interpreter()
            if self._interpreter is None:
                return
        if (tab.file.path is None or tab.is_modified()) and not self._tabs.save(tab):
            self._status.showMessage("Run cancelled – the script has to be saved first.", 5000)
            return
        script = tab.file.path
        if script is None:
            return

        self._show_output_panel()
        self._output.clear()
        self._output.append_line(f"Running {script.name} with {self._interpreter.label}")
        if self._runner.start(self._interpreter.path, script):
            self._set_running(True)

    def stop_script(self) -> None:
        self._runner.stop()

    def select_interpreter(self) -> None:
        current = self._interpreter.path if self._interpreter else self._settings.interpreter
        dialog = InterpreterDialog(current, self)
        if dialog.exec() and (info := dialog.selected()) is not None:
            self._set_interpreter(info)
            self._settings.interpreter = info.path

    def _send_input(self, text: str) -> None:
        if not self._runner.send_input(text):
            self._output.append_line("[No running script accepts input]", OutputKind.INFO)

    def _on_script_output(self, text: str, is_stderr: bool) -> None:
        self._output.append(text, OutputKind.STDERR if is_stderr else OutputKind.STDOUT)

    def _on_script_finished(self, exit_code: int, elapsed: float, stopped: bool) -> None:
        if stopped:
            self._output.append_line(f"[Process stopped after {elapsed:.2f} s]", OutputKind.FAILURE)
        elif exit_code == 0:
            self._output.append_line(
                f"[Process exited with code 0 in {elapsed:.2f} s]", OutputKind.SUCCESS
            )
        else:
            self._output.append_line(
                f"[Process exited with code {exit_code} in {elapsed:.2f} s]", OutputKind.FAILURE
            )
        self._set_running(False)

    def _on_script_error(self, message: str) -> None:
        self._output.append_line(message, OutputKind.FAILURE)
        self._set_running(False)

    def _set_running(self, running: bool) -> None:
        self.run_action.setEnabled(not running)
        self.stop_action.setEnabled(running)
        self._output.set_running(running)
        self._status.set_running(running)

    def _show_output_panel(self) -> None:
        sizes = self._splitter.sizes()
        if len(sizes) == 2 and sizes[1] == 0:
            total = sum(sizes)
            self._splitter.setSizes([total * 3 // 4, total // 4])

    # --- Interpreter -----------------------------------------------------------------

    def _init_interpreter(self) -> None:
        info = probe_interpreter(self._settings.interpreter)
        if info is None:
            info = find_default_interpreter()
        self._set_interpreter(info)

    def _set_interpreter(self, info: InterpreterInfo | None) -> None:
        self._interpreter = info
        self._status.set_interpreter(info)

    # --- Tabs, title and status ------------------------------------------------------

    def _on_current_tab_changed(self, tab: EditorTab) -> None:
        self._refresh_current_tab_info()
        self._status.set_cursor_position(*tab.cursor_line_column())

    def _refresh_current_tab_info(self) -> None:
        tab = self._tabs.current_editor()
        if tab is None:
            return
        self.setWindowTitle(f"{tab.display_name}[*] — {APP_NAME}")
        self.setWindowModified(tab.is_modified())
        self._status.set_file_info(tab.file.encoding_label, tab.file.newline_label)

    def _with_editor(self, operation: Callable[[EditorTab], None]) -> None:
        tab = self._tabs.current_editor()
        if tab is not None:
            operation(tab)
            tab.setFocus()

    def _edit_target(self) -> QPlainTextEdit | QLineEdit:
        """The text widget that menu edit commands apply to."""
        focused = QApplication.focusWidget()
        if isinstance(focused, (QPlainTextEdit, QLineEdit)):
            return focused
        tab = self._tabs.current_editor()
        return tab if tab is not None else QLineEdit()

    def _show_about(self) -> None:
        QMessageBox.about(
            self,
            f"About {APP_NAME}",
            f"<h3>{APP_NAME} {__version__}</h3>"
            "<p>A lightweight editor for writing and running Python scripts.</p>"
            f"<p>Qt {qVersion()} · PySide6 {PySide6.__version__}</p>",
        )

    # --- Window state ----------------------------------------------------------------

    def _restore_window_state(self) -> None:
        geometry = self._settings.window_geometry
        if geometry is not None:
            self.restoreGeometry(geometry)
        splitter = self._settings.splitter_state
        if splitter is not None:
            self._splitter.restoreState(splitter)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 (Qt override)
        if not self._tabs.maybe_save_all():
            event.ignore()
            return
        self._runner.shutdown()
        self._settings.window_geometry = self.saveGeometry()
        self._settings.splitter_state = self._splitter.saveState()
        self._settings.sync()
        event.accept()
