"""File state of an editor tab plus reading and (atomic) writing of text files."""

from __future__ import annotations

import codecs
import contextlib
import os
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path

ENCODING_LABELS: dict[str, str] = {
    "utf-8": "UTF-8",
    "utf-8-sig": "UTF-8 with BOM",
    "latin-1": "Latin-1",
}


@dataclass
class FileInfo:
    """Where an editor tab's text lives on disk and how it is encoded."""

    path: Path | None = None
    encoding: str = "utf-8"
    newline: str = "\n"
    untitled_name: str = "untitled"

    @property
    def display_name(self) -> str:
        return self.path.name if self.path is not None else self.untitled_name

    @property
    def encoding_label(self) -> str:
        return ENCODING_LABELS.get(self.encoding, self.encoding.upper())

    @property
    def newline_label(self) -> str:
        return "CRLF" if self.newline == "\r\n" else "LF"


@dataclass(frozen=True)
class FileContent:
    text: str
    encoding: str
    newline: str


def decode_bytes(data: bytes) -> tuple[str, str]:
    """Decode file contents: UTF-8 (with or without BOM), falling back to Latin-1."""
    if data.startswith(codecs.BOM_UTF8):
        return data[len(codecs.BOM_UTF8) :].decode("utf-8", errors="replace"), "utf-8-sig"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return data.decode("latin-1"), "latin-1"


def detect_newline(text: str) -> str:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    return "\r\n" if crlf > lf else "\n"


def read_text_file(path: Path) -> FileContent:
    text, encoding = decode_bytes(path.read_bytes())
    newline = detect_newline(text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return FileContent(text=text, encoding=encoding, newline=newline)


def write_text_file(path: Path, text: str, encoding: str = "utf-8", newline: str = "\n") -> str:
    """Write ``text`` to ``path`` atomically and return the encoding actually used.

    If the text cannot be represented in ``encoding`` (e.g. Latin-1), it is saved
    as UTF-8 instead.
    """
    if newline != "\n":
        text = text.replace("\n", newline)
    try:
        data = text.encode(encoding)
    except UnicodeEncodeError:
        encoding = "utf-8"
        data = text.encode(encoding)
    _atomic_write(path, data)
    return encoding


def _atomic_write(path: Path, data: bytes) -> None:
    """Write to a temporary file next to ``path`` and move it into place."""
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        if path.exists():
            shutil.copymode(path, tmp_path)
        else:
            umask = os.umask(0)
            os.umask(umask)
            os.chmod(tmp_path, 0o666 & ~umask)
        os.replace(tmp_path, path)
    except BaseException:
        with contextlib.suppress(OSError):
            tmp_path.unlink()
        raise
