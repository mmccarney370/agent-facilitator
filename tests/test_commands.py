import sys
from pathlib import Path

import pytest

from facilitator.core.commands import problems


@pytest.fixture
def here(tmp_path: Path) -> Path:
    (tmp_path / "app").mkdir()
    (tmp_path / "app" / "run.py").write_text("print(1)\n")
    venv = tmp_path / "app" / ".venv" / "bin"
    venv.mkdir(parents=True)
    (venv / "python").symlink_to(sys.executable)
    return tmp_path


@pytest.mark.parametrize(
    "command",
    [
        "cd app && .venv/bin/python run.py",
        "cd app && .venv/bin/python -m json.tool --help",
        "ls -la",
        "FOO=1 nice -n 10 ls && git status",
        "cd app && set -e; ls; ls",
    ],
)
def test_commands_that_would_run_are_passed(here: Path, command: str) -> None:
    assert problems(command, here) == []


@pytest.mark.parametrize(
    ("command", "found"),
    [
        # The two mistakes that taught the lesson.
        ("cd app && .venv/bin/python -m no_such_module_here", ".venv/bin/python has no module"),
        ("no-such-program-anywhere compose up", "no-such-program-anywhere: not installed"),
        ("cd nowhere && ls", "cd: there is no folder"),
        ("cd app && .venv/bin/python missing.py", "there is no script missing.py"),
        ("python3 'unfinished", "cannot be read"),
        ("ls; ls", "not joined with &&"),
        ("cd app && .venv/bin/python run.py | missing-tool", "missing-tool: not installed"),
    ],
)
def test_what_would_stop_a_command_is_named(here: Path, command: str, found: str) -> None:
    assert any(found in problem for problem in problems(command, here)), problems(command, here)


def test_nothing_after_a_missing_folder_is_judged(here: Path) -> None:
    assert problems("cd nowhere && missing-tool", here) == [
        f"cd: there is no folder {here}/nowhere"
    ]
