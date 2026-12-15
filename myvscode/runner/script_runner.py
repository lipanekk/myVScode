"""Run a Python script in a subprocess without blocking the UI.

The process is started with :func:`subprocess.Popen`; a :class:`QThread` worker reads
its stdout (and a helper thread its stderr) in small chunks and forwards the text
through Qt signals, which are delivered to the UI thread.
"""

from __future__ import annotations

import codecs
import contextlib
import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import IO, Any

from PySide6.QtCore import QObject, QThread, QTimer, Signal

from myvscode.runner.interpreter import no_window_kwargs

_READ_CHUNK_SIZE = 65536
_KILL_DELAY_MS = 2000


def build_command(interpreter: str, script: Path) -> list[str]:
    # -u: unbuffered stdout/stderr, so output shows up immediately.
    return [interpreter, "-u", str(script)]


def child_environment() -> dict[str, str]:
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def _popen_platform_kwargs() -> dict[str, Any]:
    """Start the script in its own process group so Stop can end its children too."""
    if sys.platform == "win32":
        return {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW}
    return {"start_new_session": True}


def _terminate_tree(process: subprocess.Popen[bytes]) -> None:
    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(process.pid)],
            capture_output=True,
            check=False,
            **no_window_kwargs(),
        )
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGTERM)


def _kill_tree(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    if sys.platform == "win32":
        process.kill()
    else:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)


class _NewlineNormalizer:
    """Turn ``\\r\\n`` and lone ``\\r`` into ``\\n``, also across chunk boundaries."""

    def __init__(self) -> None:
        self._pending_cr = False

    def feed(self, text: str, final: bool = False) -> str:
        if self._pending_cr:
            text = "\r" + text
            self._pending_cr = False
        if text.endswith("\r") and not final:
            text = text[:-1]
            self._pending_cr = True
        return text.replace("\r\n", "\n").replace("\r", "\n")


class _ProcessWorker(QThread):
    """Pumps a process's output into signals and waits for it to exit."""

    output = Signal(str, bool)  # text, is_stderr

    def __init__(self, process: subprocess.Popen[bytes], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process = process

    def run(self) -> None:
        stderr_reader = threading.Thread(
            target=self._pump, args=(self._process.stderr, True), daemon=True
        )
        stderr_reader.start()
        self._pump(self._process.stdout, False)
        stderr_reader.join()
        self._process.wait()

    def _pump(self, stream: IO[bytes] | None, is_stderr: bool) -> None:
        if stream is None:
            return
        decoder = codecs.getincrementaldecoder("utf-8")(errors="replace")
        normalizer = _NewlineNormalizer()
        try:
            while chunk := os.read(stream.fileno(), _READ_CHUNK_SIZE):
                text = normalizer.feed(decoder.decode(chunk))
                if text:
                    self.output.emit(text, is_stderr)
        except OSError:
            pass
        finally:
            tail = normalizer.feed(decoder.decode(b"", final=True), final=True)
            if tail:
                self.output.emit(tail, is_stderr)
            stream.close()


class ScriptRunner(QObject):
    """Runs one script at a time and reports its output through signals."""

    started = Signal(str)  # script path
    output = Signal(str, bool)  # text, is_stderr
    finished = Signal(int, float, bool)  # exit code, elapsed seconds, stopped by user
    error = Signal(str)  # the process could not be started

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process: subprocess.Popen[bytes] | None = None
        self._worker: _ProcessWorker | None = None
        self._started_at = 0.0
        self._stop_requested = False

    def is_running(self) -> bool:
        return self._worker is not None

    def start(self, interpreter: str, script: Path) -> bool:
        if self.is_running():
            return False
        try:
            process = subprocess.Popen(
                build_command(interpreter, script),
                cwd=str(script.parent),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=child_environment(),
                bufsize=0,
                **_popen_platform_kwargs(),
            )
        except (OSError, ValueError) as exc:
            self.error.emit(f"Could not start the interpreter {interpreter!r}: {exc}")
            return False

        self._process = process
        self._stop_requested = False
        self._started_at = time.monotonic()
        worker = _ProcessWorker(process, self)
        worker.output.connect(self.output)
        worker.finished.connect(self._on_worker_finished)
        self._worker = worker
        worker.start()
        self.started.emit(str(script))
        return True

    def send_input(self, text: str) -> bool:
        """Write one line to the script's stdin."""
        process = self._process
        if process is None or process.stdin is None or process.poll() is not None:
            return False
        try:
            process.stdin.write((text + "\n").encode("utf-8"))
            process.stdin.flush()
        except (OSError, ValueError):
            return False
        return True

    def stop(self) -> None:
        """Terminate the script and its child processes."""
        process = self._process
        if process is None or process.poll() is not None:
            return
        self._stop_requested = True
        _terminate_tree(process)
        QTimer.singleShot(_KILL_DELAY_MS, lambda: _kill_tree(process))

    def shutdown(self, timeout_ms: int = 3000) -> None:
        """Stop a running script and wait for the worker thread (used on exit)."""
        worker, process = self._worker, self._process
        if worker is None or process is None:
            return
        self.stop()
        if not worker.wait(timeout_ms):
            _kill_tree(process)
            worker.wait(timeout_ms)

    def _on_worker_finished(self) -> None:
        process, worker = self._process, self._worker
        self._process = None
        self._worker = None
        if worker is not None:
            worker.deleteLater()
        if process is None:
            return
        if process.stdin is not None:
            with contextlib.suppress(OSError):
                process.stdin.close()
        exit_code = process.returncode if process.returncode is not None else -1
        elapsed = time.monotonic() - self._started_at
        self.finished.emit(exit_code, elapsed, self._stop_requested)
