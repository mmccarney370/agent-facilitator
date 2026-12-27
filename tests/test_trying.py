"""Trying what a step built: in a container without a way out, on a copy, and gone afterwards."""

# ruff: noqa: F811
from __future__ import annotations

import asyncio
import os
import pty
import select
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_build import go, planned, project  # noqa: F401
from test_page import add_config
from test_whole_run import ONE, TWO

from facilitator import cli
from facilitator.core import trying
from facilitator.workspace.sandbox import Sandbox

SRC = Path(trying.__file__).parents[2]


def files(folder: Path, **some: str) -> Path:
    for name, text in some.items():
        path = folder / name.replace("__in__", "/").replace("_py", ".py")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    return folder


MAIN = 'if __name__ == "__main__":\n    main()\n'


def test_it_finds_how_the_program_starts(tmp_path: Path) -> None:
    assert trying.ways(files(tmp_path / "none", quiz_py="x = 1")) == []
    assert trying.ways(files(tmp_path / "one", costs_py=MAIN, other_py="")) == ["python3 costs.py"]
    package = files(tmp_path / "two", costs__in____main___py="") / "costs"
    (package / "__main__.py").write_text("")
    assert trying.ways(tmp_path / "two") == ["python3 -m costs"]
    inner = tmp_path / "three" / "src" / "costs"
    inner.mkdir(parents=True)
    (inner / "__main__.py").write_text("")
    assert trying.ways(tmp_path / "three") == ["PYTHONPATH=src python3 -m costs"]


def test_tests_links_and_odd_names_are_no_programs(tmp_path: Path) -> None:
    folder = files(tmp_path / "x", test_a_py=MAIN, conftest_py=MAIN, setup_py=MAIN, a_py=MAIN)
    (folder / "tests").mkdir()
    (folder / "tests" / "b.py").write_text(MAIN)
    (folder / "c.py").symlink_to("/etc/passwd")
    (folder / "d\x1b[2J.py").write_text(MAIN)
    (folder / "e; rm -rf x.py").write_text(MAIN)
    assert trying.ways(folder) == ["python3 'e; rm -rf x.py'", "python3 a.py"]


async def test_the_owner_may_say_the_number_alone(project: Path) -> None:
    build = planned(project)
    with pytest.raises(ValueError, match="No step is built yet"):
        trying.step_named(build, "1")
    await go(build, project)
    assert [trying.step_named(build, one) for one in ("1", "s1", "S2")] == ["S1", "S1", "S2"]
    with pytest.raises(ValueError, match=r"7 isn't built .* Built: S1, S2"):
        trying.step_named(build, "7")


async def test_it_gets_the_files_as_that_step_left_them(
    project: Path,
    tmp_path: Path,
) -> None:
    build = planned(project)
    await go(build, project)
    for step, text in (("S1", ONE), ("S2", ONE + TWO)):
        folder = tmp_path / step
        build.snapshots.write_tree(trying.commit_of(build, step), folder)
        assert (folder / "a.py").read_text() == text


async def test_what_it_changed_is_shown_without_our_own_words(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    build = planned(project)
    await go(build, project)
    said = trying.changed(build, "S2")
    assert said.startswith("diff --git a/a.py b/a.py") and "facilitator" not in said.lower()
    monkeypatch.setattr(trying, "LONGEST", 40)
    assert "It goes on for" in (short := trying.changed(build, "S2")) and "show" in short
    with pytest.raises(ValueError, match="isn't built"):
        trying.changed(build, "S9")


def test_the_container_has_the_locks_of_the_agents(tmp_path: Path) -> None:
    base = Sandbox(tmp_path, proxy_dir=tmp_path, locked=("a",))
    args = trying.inside(tmp_path, base, "x", "python3 a.py")
    line = " ".join(args)
    for lock in ("--network none", "--cap-drop ALL", "--security-opt no-new-privileges",
                 "--read-only", "--memory 4g", "--pids-limit 512"):  # fmt: skip
        assert lock in line
    assert [one for one in args if one.startswith("type=bind")] == [
        f"type=bind,source={tmp_path},target=/workspace"
    ]


def test_it_needs_a_terminal(project: Path, monkeypatch: pytest.MonkeyPatch,
                             capsys: pytest.CaptureFixture[str]) -> None:  # fmt: skip
    planned(project)
    monkeypatch.setattr(cli, "at_a_terminal", lambda: False)
    assert cli.main(["try", "S1", str(project)]) == 1
    assert "Run this in a terminal" in capsys.readouterr().err


# --- The window. ---


def stand_in(folder: Path, name: str, code: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text(f"#!/bin/sh\n{code}\n")
    (folder / name).chmod(0o755)


def test_a_window_gets_our_own_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    assert not trying.open_window(tmp_path, "S1")  # There is no terminal at all.
    note, bin_ = tmp_path / "note", tmp_path / "bin"
    stand_in(bin_, "broken", "exit 1")
    stand_in(bin_, "good", f'echo "$@" > {note}')
    monkeypatch.setenv("PATH", f"{bin_}:{os.environ['PATH']}")
    monkeypatch.setenv("FACILITATOR_HOME", "/a home")
    monkeypatch.setattr(
        trying, "TERMINALS", (("missing", ()), ("broken", ("-e",)), ("good", ("--",)))
    )
    assert trying.open_window(tmp_path / "my game", "S1")
    said = note.read_text()
    assert said.startswith("-- env FACILITATOR_HOME=/a home ")
    assert said.endswith(f"-m facilitator.cli try S1 {tmp_path}/my game --wait\n")


# --- The real container. ---


class Terminal:
    """A person at a terminal, in place of the window."""

    def __init__(self, project: Path, step: str = "S1") -> None:
        self.pid, self.end = pty.fork()
        if self.pid == 0:
            os.environ["PYTHONPATH"] = str(SRC)
            os.execv(sys.executable, [sys.executable, "-m", "facilitator.cli", "try", step,
                                      str(project)])  # fmt: skip
        self.seen = ""

    def until(self, text: str, seconds: float = 60) -> str:
        end = time.monotonic() + seconds
        while text not in self.seen:
            assert time.monotonic() < end, f"never came: {text}\n{self.seen}"
            if select.select([self.end], [], [], 0.2)[0]:
                try:
                    self.seen += os.read(self.end, 65536).decode(errors="replace")
                except OSError:
                    break
        assert text in self.seen, self.seen
        before, self.seen = self.seen.split(text, 1)
        return before

    def type(self, line: str) -> None:
        os.write(self.end, f"{line}\n".encode())

    def code(self) -> int:
        return os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])


PROGRAM = """import pathlib, socket

def one():
    return 1

if __name__ == "__main__":
    print("name?")
    pathlib.Path("kept.txt").write_text(input())
    try:
        socket.create_connection(("1.1.1.1", 53), 3)
        print("NET-OPEN")
    except OSError:
        print("NET-CLOSED")
    while True:
        input()
"""


def containers() -> str:
    asked = ["docker", "ps", "--all", "--quiet", "--filter", "name=facilitator-try-"]
    return subprocess.run(asked, capture_output=True, text=True, check=True).stdout


def copies() -> set[str]:
    return {one.name for one in Path("/tmp").glob("facilitator-try-*")}


@pytest.mark.docker
@pytest.mark.skipif(shutil.which("docker") is None, reason="needs docker")
async def test_a_real_program_reaches_nothing_and_leaves_nothing(
    project: Path,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setattr("test_build.ONE", PROGRAM)
    add_config(project)
    build = planned(project)
    await go(build, project)
    secret = tmp_path / "secret"
    secret.write_text("MINE")
    before = copies()

    def person() -> None:
        at = Terminal(project)
        assert "It starts now" in at.until("name?")
        at.type("Ana")
        at.until("NET-CLOSED")
        os.write(at.end, b"\x03")  # Ctrl+C ends the program, and not the window.
        at.until("trying> ")
        at.type(
            f"cat kept.txt; echo; cat {secret} || echo NO-FILE; ls {Path.home()} || echo NO-HOME"
        )
        at.until("Ana")
        assert "MINE" not in at.until("NO-HOME\r")
        at.type("touch /etc/x || echo NO-SYSTEM; ls /sys/class/net | tr '\\n' ' '; echo; id -u")
        at.until("NO-SYSTEM\r")
        assert "eth" not in at.until(f"{os.getuid()}\r")
        at.type("exit")
        at.until("Closed. The copy is deleted.")
        assert at.code() == 0
        # And if the window is simply closed.
        at = Terminal(project)
        at.until("name?")
        os.kill(at.pid, signal.SIGHUP)
        assert at.code() != 0

    await asyncio.to_thread(person)
    assert not containers() and copies() <= before
    assert not (build.work / "kept.txt").exists()  # Nothing of it is in the project.
    assert build.to_judge() == ["S1", "S2"]
