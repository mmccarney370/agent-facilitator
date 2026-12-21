"""Checks the experiment's hidden tests, so that a failure there means the agent's work."""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

PATH = Path(__file__).parents[1] / "experiments/2026-12-21-local-model/tasks.py"
_spec = importlib.util.spec_from_file_location("local_model_tasks", PATH)
assert _spec is not None and _spec.loader is not None
_module = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = _module
_spec.loader.exec_module(_module)

ANSWERS = {
    "slugify": {
        "textlib.py": """
import re
def slugify(text, max_length=40):
    slug = re.sub("[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_length].rstrip("-") or "untitled"
"""
    },
    "paginate": {
        "paging.py": """
def page_count(items, size):
    return max(1, -(-len(items) // size))
def get_page(items, page, size):
    if page < 1 or page > page_count(items, size):
        raise IndexError(page)
    return items[(page - 1) * size : page * size]
"""
    },
    "config": {
        "config.py": """
def parse(text):
    settings = {}
    for number, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            raise ValueError(f"line {number}: no '='")
        key, value = line.split("=", 1)
        settings[key.strip()] = value.strip()
    return settings
""",
        "server.py": """
from config import parse
def address(text):
    settings = parse(text)
    return settings["host"] + ":" + settings.get("port", "8080")
""",
    },
}


@pytest.mark.parametrize("task", _module.TASKS, ids=lambda task: task.name)
def test_hidden_tests_accept_a_right_answer_and_reject_the_start(
    task: _module.Task,  # type: ignore[name-defined]
    tmp_path: Path,
) -> None:
    def passes(files: dict[str, str]) -> bool:
        for name, content in {**files, "test_hidden.py": task.hidden_test}.items():
            (tmp_path / name).write_text(content)
        argv = [sys.executable, "-B", "-m", "unittest", "-q", "test_hidden"]
        return subprocess.run(argv, cwd=tmp_path, capture_output=True).returncode == 0

    assert not passes(task.files)
    assert passes({**task.files, **ANSWERS[task.name]})
