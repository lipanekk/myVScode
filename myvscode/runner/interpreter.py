"""Finding and validating Python interpreters."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from typing import Any

_VERSION_SNIPPET = "import sys; print('%d.%d.%d' % sys.version_info[:3])"
_VERSION_PATTERN = re.compile(r"\d+\.\d+\.\d+")


@dataclass(frozen=True)
class InterpreterInfo:
    path: str
    version: str

    @property
    def label(self) -> str:
        return f"Python {self.version}"


def no_window_kwargs() -> dict[str, Any]:
    """``subprocess`` arguments that stop Windows from flashing a console window."""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def probe_interpreter(path: str | None, timeout: float = 5.0) -> InterpreterInfo | None:
    """Run ``path`` and return its version, or ``None`` if it is not a working Python."""
    if not path:
        return None
    try:
        result = subprocess.run(
            [path, "-c", _VERSION_SNIPPET],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            **no_window_kwargs(),
        )
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    version = result.stdout.strip()
    if result.returncode != 0 or not _VERSION_PATTERN.fullmatch(version):
        return None
    return InterpreterInfo(path=path, version=version)


def candidate_interpreters() -> list[str]:
    """Interpreters worth offering: ``python3``/``python`` on PATH, then our own."""
    candidates = [shutil.which("python3"), shutil.which("python"), sys.executable]
    unique: list[str] = []
    for candidate in candidates:
        if candidate and candidate not in unique:
            unique.append(candidate)
    return unique


def find_default_interpreter() -> InterpreterInfo | None:
    for path in candidate_interpreters():
        info = probe_interpreter(path)
        if info is not None:
            return info
    return None
