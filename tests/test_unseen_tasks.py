"""Checks the answer key of the unseen tasks before any model is judged by it."""

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "experiments/2026-12-21-unseen-tasks"))
from controls import CONTROLS
from unseen import TASKS, Unseen


@pytest.mark.parametrize("task", TASKS, ids=lambda task: task.name)
def test_hidden_tests_accept_only_right_answers(task: Unseen, tmp_path: Path) -> None:
    def passes(files: dict[str, str]) -> bool:
        for name, content in {**files, "test_hidden.py": task.hidden_test}.items():
            (tmp_path / name).write_text(content)
        argv = [sys.executable, "-B", "-m", "unittest", "-q", "test_hidden"]
        return subprocess.run(argv, cwd=tmp_path, capture_output=True).returncode == 0

    assert not passes(task.files)
    assert passes({**task.files, **task.right})
    controls = CONTROLS[task.name]
    assert len({str(files) for files in (task.right, *controls)}) == 4
    for files in controls:
        assert passes({**task.files, **files})
    ids = {item.id for item in task.step.requirements}
    for broken, files in task.wrong.items():
        assert broken in ids
        assert files != task.right
        assert not passes({**task.files, **files}), broken
