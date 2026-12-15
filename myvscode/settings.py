"""Persistent user settings backed by :class:`QSettings`."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings

from myvscode import APP_NAME

_INTERPRETER = "run/interpreter"
_LAST_DIRECTORY = "files/last_directory"
_GEOMETRY = "window/geometry"
_SPLITTER = "window/splitter"


class Settings:
    """Typed access to the values myVScode remembers between sessions."""

    def __init__(self, store: QSettings | None = None) -> None:
        self._store = store if store is not None else QSettings(APP_NAME, APP_NAME)

    @property
    def interpreter(self) -> str | None:
        value = self._store.value(_INTERPRETER)
        return str(value) if value else None

    @interpreter.setter
    def interpreter(self, path: str | None) -> None:
        if path:
            self._store.setValue(_INTERPRETER, path)
        else:
            self._store.remove(_INTERPRETER)

    @property
    def last_directory(self) -> str:
        value = self._store.value(_LAST_DIRECTORY)
        if value and Path(str(value)).is_dir():
            return str(value)
        return str(Path.home())

    @last_directory.setter
    def last_directory(self, directory: str) -> None:
        self._store.setValue(_LAST_DIRECTORY, directory)

    @property
    def window_geometry(self) -> QByteArray | None:
        return self._byte_array(_GEOMETRY)

    @window_geometry.setter
    def window_geometry(self, value: QByteArray) -> None:
        self._store.setValue(_GEOMETRY, value)

    @property
    def splitter_state(self) -> QByteArray | None:
        return self._byte_array(_SPLITTER)

    @splitter_state.setter
    def splitter_state(self, value: QByteArray) -> None:
        self._store.setValue(_SPLITTER, value)

    def sync(self) -> None:
        self._store.sync()

    def _byte_array(self, key: str) -> QByteArray | None:
        value = self._store.value(key)
        return value if isinstance(value, QByteArray) and not value.isEmpty() else None
