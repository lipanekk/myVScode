from __future__ import annotations

import sys
from pathlib import Path

from pytestqt.qtbot import QtBot

from myvscode.runner.interpreter import find_default_interpreter, probe_interpreter
from myvscode.runner.script_runner import ScriptRunner, _NewlineNormalizer

TIMEOUT_MS = 15000


class Collector:
    def __init__(self, runner: ScriptRunner) -> None:
        self.stdout: list[str] = []
        self.stderr: list[str] = []
        runner.output.connect(self.on_output)

    def on_output(self, text: str, is_stderr: bool) -> None:
        (self.stderr if is_stderr else self.stdout).append(text)

    @property
    def out(self) -> str:
        return "".join(self.stdout)

    @property
    def err(self) -> str:
        return "".join(self.stderr)


def write_script(tmp_path: Path, code: str) -> Path:
    script = tmp_path / "script.py"
    script.write_text(code, encoding="utf-8")
    return script


def test_stdout_stderr_and_exit_code(qtbot: QtBot, tmp_path: Path) -> None:
    script = write_script(
        tmp_path,
        "import sys\nprint('hello ěščř')\nprint('oops', file=sys.stderr)\nsys.exit(3)\n",
    )
    runner = ScriptRunner()
    output = Collector(runner)
    with qtbot.waitSignal(runner.finished, timeout=TIMEOUT_MS) as blocker:
        assert runner.start(sys.executable, script)
        assert runner.is_running()
    exit_code, elapsed, stopped = blocker.args
    assert exit_code == 3
    assert elapsed >= 0
    assert not stopped
    assert output.out == "hello ěščř\n"
    assert output.err == "oops\n"
    assert not runner.is_running()


def test_working_directory_is_script_folder(qtbot: QtBot, tmp_path: Path) -> None:
    script = write_script(tmp_path, "import os\nprint(os.getcwd())\n")
    runner = ScriptRunner()
    output = Collector(runner)
    with qtbot.waitSignal(runner.finished, timeout=TIMEOUT_MS):
        runner.start(sys.executable, script)
    assert Path(output.out.strip()).resolve() == tmp_path.resolve()


def test_input_is_sent_to_stdin(qtbot: QtBot, tmp_path: Path) -> None:
    script = write_script(tmp_path, "name = input('Name: ')\nprint('Hi', name)\n")
    runner = ScriptRunner()
    output = Collector(runner)
    with qtbot.waitSignal(runner.finished, timeout=TIMEOUT_MS) as blocker:
        runner.start(sys.executable, script)
        # The prompt arrives before the newline: output is unbuffered.
        qtbot.waitUntil(lambda: "Name: " in output.out, timeout=TIMEOUT_MS)
        assert runner.send_input("Ada")
    assert blocker.args[0] == 0
    assert output.out == "Name: Hi Ada\n"


def test_stop_terminates_endless_script(qtbot: QtBot, tmp_path: Path) -> None:
    script = write_script(
        tmp_path, "import time\nprint('started')\nwhile True:\n    time.sleep(0.05)\n"
    )
    runner = ScriptRunner()
    output = Collector(runner)
    with qtbot.waitSignal(runner.finished, timeout=TIMEOUT_MS) as blocker:
        runner.start(sys.executable, script)
        qtbot.waitUntil(lambda: "started" in output.out, timeout=TIMEOUT_MS)
        runner.stop()
    exit_code, _elapsed, stopped = blocker.args
    assert stopped
    assert exit_code != 0


def test_only_one_script_at_a_time(qtbot: QtBot, tmp_path: Path) -> None:
    script = write_script(tmp_path, "import time\ntime.sleep(0.3)\n")
    runner = ScriptRunner()
    with qtbot.waitSignal(runner.finished, timeout=TIMEOUT_MS):
        assert runner.start(sys.executable, script)
        assert not runner.start(sys.executable, script)


def test_missing_interpreter_reports_error(qtbot: QtBot, tmp_path: Path) -> None:
    script = write_script(tmp_path, "print('never')\n")
    runner = ScriptRunner()
    with qtbot.waitSignal(runner.error, timeout=TIMEOUT_MS) as blocker:
        assert not runner.start(str(tmp_path / "no-such-python"), script)
    assert "Could not start" in blocker.args[0]
    assert not runner.is_running()


def test_shutdown_waits_for_the_process(qtbot: QtBot, tmp_path: Path) -> None:
    script = write_script(tmp_path, "import time\nprint('x')\ntime.sleep(60)\n")
    runner = ScriptRunner()
    output = Collector(runner)
    runner.start(sys.executable, script)
    qtbot.waitUntil(lambda: "x" in output.out, timeout=TIMEOUT_MS)
    runner.shutdown(timeout_ms=5000)
    qtbot.waitUntil(lambda: not runner.is_running(), timeout=TIMEOUT_MS)


def test_newline_normalizer_handles_split_crlf() -> None:
    normalizer = _NewlineNormalizer()
    assert normalizer.feed("a\r") == "a"
    assert normalizer.feed("\nb\rc") == "\nb\nc"
    assert normalizer.feed("\r", final=True) == "\n"


def test_probe_interpreter() -> None:
    info = probe_interpreter(sys.executable)
    assert info is not None
    assert info.version.startswith(f"{sys.version_info.major}.{sys.version_info.minor}.")
    assert info.label.startswith("Python 3.")
    assert probe_interpreter("/definitely/not/python") is None
    assert probe_interpreter(None) is None
    assert find_default_interpreter() is not None
