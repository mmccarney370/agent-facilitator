"""What was lost in the sealed run is counted from what the run saved, and only after the score."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import lost_checks as c


def task(goal: str = "Add.", files: dict[str, str] | None = None) -> dict[str, Any]:
    needs = [{"id": name, "text": "x", "example": "assert 1"} for name in ("R1", "R2")]
    return {"name": "t", "goal": goal, "requirements": needs, "files": files or {"a.py": ""}}


def result(state: str = "done") -> dict[str, Any]:
    one, two = ({"requirement": name, "code": "assert 1"} for name in ("R1", "R2"))
    replies = [{"checks": [one, two]}, {"checks": [one, two, two]}, {"checks": [one]}, None]
    return {
        "written": {
            "checks": [[one, two], [one], []],
            "solutions": [{"a.py": ""}, None, None],
            "trials": ["x", "y", None],
            "replies": [{"seed": 1, "reply": reply} for reply in replies],
        },
        "work": {"p": {"states": {"strict": state}, "solutions": 1}},
    }


def test_what_is_missing_is_counted_from_what_was_kept_and_what_came() -> None:
    assert c.lost(task(), result()) == {
        "groups without a check": 1,
        "requirements with fewer than two groups": 1,
        "checks thrown away": 3,
        "second solutions missing": 2,
        "scripts missing": 1,
        "no usable reply": 1,
        "fewer than two second solutions counted": 1,
    }
    assert c.lost(task(), {"work": {}}) == {"not judged": 1}


@pytest.mark.parametrize(
    ("one", "unittest", "tests"),
    [
        (task(), False, False),
        (task("Write a test with UnitTest."), True, False),
        (task(files={"a.py": "import unittest"}), True, False),
        (task(files={"tests/data.txt": ""}), False, True),
        (task(files={"test_a.py": "assert 1"}), False, True),
        (task(files={"pkg/a_test.py": "assert 1"}), False, True),
        (task(files={"contest.py": "", "testing.md": "", "latest/a.py": ""}), False, False),
    ],
)
def test_the_groups(one: dict[str, Any], unittest: bool, tests: bool) -> None:
    assert (c.speaks_of_unittest(one), c.starts_with_tests(one)) == (unittest, tests)


def test_each_group_gets_its_own_line() -> None:
    lines = c.table(
        [task(), task("with unittest")],
        [result(), result("unproven")],
        {"p": {"correct": True}},
    )
    assert "| all | 2 | 0 / 0 / 0 | 0 / 1 / 1 |" in lines
    assert "| speaks of unittest | 1 | 0 / 0 / 0 | 0 / 1 / 0 |" in lines
    assert "| neither | 1 | 0 / 0 / 0 | 0 / 0 / 1 |" in lines


def test_nothing_is_counted_before_the_score_is_public(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import sealed_run

    monkeypatch.setattr(c, "HERE", tmp_path)
    monkeypatch.setattr(sealed_run, "fetch", lambda: None)
    public: list[str] = []
    monkeypatch.setattr(sealed_run, "pushed", lambda name: public)
    monkeypatch.setattr(c, "SET", tmp_path / "nobody may look here yet")
    with pytest.raises(SystemExit, match="no score yet"):
        c.main()
    (tmp_path / "score.txt").write_text("## The claim\n")
    with pytest.raises(SystemExit, match="not on GitHub"):
        c.main()
    public.append("## The claim\n")
    with pytest.raises(FileNotFoundError):  # Now it goes on, to the set.
        c.main()
