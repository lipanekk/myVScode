"""Tabbed editors: creating, opening, saving and closing files."""

from __future__ import annotations

from collections.abc import Iterable
from enum import Enum, auto
from functools import partial
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFileDialog, QMessageBox, QTabWidget, QWidget

from myvscode.editor.code_editor import CodeEditor
from myvscode.editor.document import FileInfo, read_text_file, write_text_file
from myvscode.settings import Settings

FILE_FILTER = "Python files (*.py *.pyw);;All files (*)"
MODIFIED_MARK = " ●"


class SaveChoice(Enum):
    SAVE = auto()
    DISCARD = auto()
    CANCEL = auto()


class EditorTab(CodeEditor):
    """A code editor that knows which file it belongs to."""

    def __init__(self, file_info: FileInfo, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.file = file_info

    @property
    def display_name(self) -> str:
        return self.file.display_name

    def is_modified(self) -> bool:
        return self.document().isModified()


class EditorTabs(QTabWidget):
    """Owns the open editors. There is always at least one tab once started."""

    current_tab_changed = Signal(object)  # EditorTab
    cursor_position_changed = Signal(int, int)  # line, column of the current tab
    modification_changed = Signal(bool)  # modified flag of the current tab
    file_info_changed = Signal()  # the current tab was saved (name/encoding may differ)
    status_message = Signal(str)

    def __init__(self, settings: Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._settings = settings
        self._untitled_counter = 0
        self.setTabsClosable(True)
        self.setMovable(True)
        self.setDocumentMode(True)
        self.setUsesScrollButtons(True)
        self.setElideMode(Qt.TextElideMode.ElideRight)
        self.tabCloseRequested.connect(self.close_tab)
        self.currentChanged.connect(self._on_current_changed)

    # --- Access --------------------------------------------------------------------

    def editor_at(self, index: int) -> EditorTab | None:
        widget = self.widget(index)
        return widget if isinstance(widget, EditorTab) else None

    def editors(self) -> list[EditorTab]:
        return [tab for index in range(self.count()) if (tab := self.editor_at(index))]

    def current_editor(self) -> EditorTab | None:
        widget = self.currentWidget()
        return widget if isinstance(widget, EditorTab) else None

    def find_tab(self, path: Path) -> EditorTab | None:
        resolved = path.resolve()
        return next((tab for tab in self.editors() if tab.file.path == resolved), None)

    # --- File operations -------------------------------------------------------------

    def new_file(self) -> EditorTab:
        self._untitled_counter += 1
        return self._add_tab(FileInfo(untitled_name=f"untitled-{self._untitled_counter}"))

    def open_dialog(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(
            self, "Open File", self._settings.last_directory, FILE_FILTER
        )
        self.open_files(Path(path) for path in paths)

    def open_files(self, paths: Iterable[Path]) -> None:
        for path in paths:
            self.open_path(path)

    def open_path(self, path: Path) -> EditorTab | None:
        path = path.resolve()
        existing = self.find_tab(path)
        if existing is not None:
            self.setCurrentWidget(existing)
            return existing
        try:
            content = read_text_file(path)
        except OSError as exc:
            self._show_error("Open File", f"Could not open {path}:\n{exc}")
            return None

        reusable = self._reusable_tab()
        info = FileInfo(path=path, encoding=content.encoding, newline=content.newline)
        tab = self._add_tab(info, content.text)
        if reusable is not None:
            self._remove_tab(reusable)
        self._settings.last_directory = str(path.parent)
        return tab

    def save(self, tab: EditorTab | None = None) -> bool:
        tab = tab or self.current_editor()
        if tab is None:
            return False
        if tab.file.path is None:
            return self.save_as(tab)
        return self._write(tab, tab.file.path)

    def save_as(self, tab: EditorTab | None = None) -> bool:
        tab = tab or self.current_editor()
        if tab is None:
            return False
        path = self._ask_save_path(tab)
        if path is None:
            return False
        return self._write(tab, path)

    def close_tab(self, index: int) -> bool:
        tab = self.editor_at(index)
        if tab is None:
            return True
        if not self.maybe_save(tab):
            return False
        self._remove_tab(tab)
        if self.count() == 0:
            self.new_file()
        return True

    def close_current(self) -> bool:
        return self.close_tab(self.currentIndex())

    def maybe_save(self, tab: EditorTab) -> bool:
        """Ask about unsaved changes. Returns ``False`` if the user cancelled."""
        if not tab.is_modified():
            return True
        self.setCurrentWidget(tab)
        choice = self._ask_save_changes(tab)
        if choice is SaveChoice.SAVE:
            return self.save(tab)
        return choice is SaveChoice.DISCARD

    def maybe_save_all(self) -> bool:
        return all(self.maybe_save(tab) for tab in self.editors())

    def next_tab(self) -> None:
        if self.count() > 1:
            self.setCurrentIndex((self.currentIndex() + 1) % self.count())

    def previous_tab(self) -> None:
        if self.count() > 1:
            self.setCurrentIndex((self.currentIndex() - 1) % self.count())

    # --- Dialogs (separate methods so tests can replace them) --------------------------

    def _ask_save_changes(self, tab: EditorTab) -> SaveChoice:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Unsaved Changes")
        box.setText(f"Do you want to save the changes to {tab.display_name}?")
        box.setInformativeText("Your changes will be lost if you don't save them.")
        box.setStandardButtons(
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel
        )
        box.setDefaultButton(QMessageBox.StandardButton.Save)
        box.setEscapeButton(QMessageBox.StandardButton.Cancel)
        box.button(QMessageBox.StandardButton.Discard).setText("Don't Save")
        result = box.exec()
        if result == QMessageBox.StandardButton.Save:
            return SaveChoice.SAVE
        if result == QMessageBox.StandardButton.Discard:
            return SaveChoice.DISCARD
        return SaveChoice.CANCEL

    def _ask_save_path(self, tab: EditorTab) -> Path | None:
        if tab.file.path is not None:
            start = str(tab.file.path)
        else:
            start = str(Path(self._settings.last_directory) / f"{tab.file.untitled_name}.py")
        filename, _ = QFileDialog.getSaveFileName(self, "Save As", start, FILE_FILTER)
        if not filename:
            return None
        path = Path(filename)
        return path if path.suffix else path.with_suffix(".py")

    def _show_error(self, title: str, message: str) -> None:
        QMessageBox.critical(self, title, message)

    # --- Internals -------------------------------------------------------------------

    def _add_tab(self, info: FileInfo, text: str = "") -> EditorTab:
        tab = EditorTab(info)
        if text:
            tab.setPlainText(text)
        tab.document().setModified(False)
        tab.document().modificationChanged.connect(partial(self._on_modification_changed, tab))
        tab.cursorPositionChanged.connect(partial(self._on_cursor_moved, tab))
        index = self.addTab(tab, info.display_name)
        self._refresh_tab_title(tab)
        self.setCurrentIndex(index)
        tab.setFocus()
        return tab

    def _remove_tab(self, tab: EditorTab) -> None:
        self.removeTab(self.indexOf(tab))
        tab.deleteLater()

    def _reusable_tab(self) -> EditorTab | None:
        """The current tab, if it is an empty, untouched untitled tab a file can replace."""
        tab = self.current_editor()
        if tab and tab.file.path is None and not tab.is_modified() and not tab.toPlainText():
            return tab
        return None

    def _write(self, tab: EditorTab, path: Path) -> bool:
        try:
            encoding = write_text_file(path, tab.toPlainText(), tab.file.encoding, tab.file.newline)
        except OSError as exc:
            self._show_error("Save File", f"Could not save {path}:\n{exc}")
            return False
        if encoding != tab.file.encoding:
            self.status_message.emit(f"{path.name} contained new characters; saved as UTF-8")
        else:
            self.status_message.emit(f"Saved {path.name}")
        tab.file.path = path.resolve()
        tab.file.encoding = encoding
        tab.document().setModified(False)
        self._refresh_tab_title(tab)
        self._settings.last_directory = str(path.parent)
        if tab is self.current_editor():
            self.file_info_changed.emit()
        return True

    def _refresh_tab_title(self, tab: EditorTab) -> None:
        index = self.indexOf(tab)
        if index < 0:
            return
        title = tab.display_name + (MODIFIED_MARK if tab.is_modified() else "")
        self.setTabText(index, title)
        self.setTabToolTip(index, str(tab.file.path) if tab.file.path else tab.display_name)

    def _on_modification_changed(self, tab: EditorTab, modified: bool) -> None:
        self._refresh_tab_title(tab)
        if tab is self.current_editor():
            self.modification_changed.emit(modified)

    def _on_cursor_moved(self, tab: EditorTab) -> None:
        if tab is self.current_editor():
            self.cursor_position_changed.emit(*tab.cursor_line_column())

    def _on_current_changed(self, index: int) -> None:
        tab = self.editor_at(index)
        if tab is not None:
            self.current_tab_changed.emit(tab)
