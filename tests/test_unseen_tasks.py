"""Checks the answer key of the unseen tasks before any model is judged by it."""

import subprocess
import sys
from pathlib import Path

import pytest

EXPERIMENTS = Path(__file__).parents[1] / "experiments"
sys.path[:0] = [
    str(EXPERIMENTS / f"2026-12-21-{name}")
    for name in ("unseen-tasks", "check-writers", "examples", "second-solution")
]
import fresh_tasks  # noqa: E402
import more_tasks  # noqa: E402
import sixteen_tasks  # noqa: E402
from controls import CONTROLS  # noqa: E402
from unseen import TASKS, Unseen  # noqa: E402

ALL = TASKS + more_tasks.TASKS + fresh_tasks.TASKS + sixteen_tasks.TASKS


def test_no_two_tasks_share_a_name() -> None:
    assert len({task.name for task in ALL}) == len(ALL)


@pytest.mark.parametrize(
    "task",
    ALL,
    ids=lambda task: task.name,
)
def test_hidden_tests_accept_only_right_answers(task: Unseen, tmp_path: Path) -> None:
    def passes(files: dict[str, str], hangs: bool = False) -> bool:
        for name, content in {**files, "test_hidden.py": task.hidden_test}.items():
            (tmp_path / name).write_text(content)
        argv = [sys.executable, "-B", "-m", "unittest", "-q", "test_hidden"]
        # Right answers get plenty of time: "roman" needs 45 seconds when the machine is full.
        try:
            done = subprocess.run(
                argv, cwd=tmp_path, capture_output=True, timeout=4 if hangs else 240
            )
        except subprocess.TimeoutExpired:
            return False
        return done.returncode == 0

    assert not passes(task.files)
    assert passes({**task.files, **task.right})
    controls = (CONTROLS | more_tasks.CONTROLS | fresh_tasks.CONTROLS | sixteen_tasks.CONTROLS)[
        task.name
    ]
    assert len({str(files) for files in (task.right, *controls)}) == 4
    for files in controls:
        assert passes({**task.files, **files})
    ids = {item.id for item in task.step.requirements}
    for broken, files in task.wrong.items():
        assert broken in ids
        assert files != task.right
        hangs = (task.name, broken) in sixteen_tasks.HANGS
        assert not passes({**task.files, **files}, hangs), broken
