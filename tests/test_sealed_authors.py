"""The transcripts of the sealed tasks' authors: a look outside of their folder is noticed."""

import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import authors

PLACE = Path("/var/tmp/small-tasks/x")


def found(tmp_path: Path, name: str, given: dict[str, str]) -> dict[str, int]:
    log = tmp_path / "log.jsonl"
    use = {"type": "tool_use", "name": name, "input": given}
    log.write_text(
        json.dumps({"type": "system", "message": "a text"})
        + "\nnot json\n"
        + json.dumps({"type": "assistant", "message": {"content": [use]}})
    )
    rows = dict(authors.looked(log, PLACE))
    assert rows.pop(f"uses of {name}") == 1
    return rows


@pytest.mark.parametrize(
    "name, given, what",
    [
        ("Bash", {"command": "cat ../../x"}, "commands that name a place outside"),
        ("Bash", {"command": "ls ~/notes"}, "commands that name a place outside"),
        ("Read", {"file_path": "/etc/passwd"}, "files outside"),
        ("Read", {"file_path": "../y/task.json"}, "files outside"),
        ("Write", {"content": "open('/home/x/a')"}, "files that name a place outside"),
        ("Edit", {"new_string": "import urllib.request"}, "files that name the web"),
        ("Bash", {"command": "echo agent-facilitator"}, "named this project"),
        ("WebFetch", {"url": "x"}, "other tools"),
    ],
)
def test_a_look_outside_is_noticed(
    tmp_path: Path, name: str, given: dict[str, Any], what: str
) -> None:
    assert found(tmp_path, name, given) == {what: 1}


@pytest.mark.parametrize(
    "name, given",
    [
        ("Bash", {"command": f"python3 {PLACE}/01/tests.py"}),
        ("Write", {"file_path": f"{PLACE}/01/a.py", "content": 'x = a / b\ny = "/".join(z)'}),
        ("Read", {"file_path": "01/task.json"}),
    ],
)
def test_ordinary_work_is_not(tmp_path: Path, name: str, given: dict[str, Any]) -> None:
    assert found(tmp_path, name, given) == {}
