"""The search for rare mistakes in pieces that are graded right. Made-up tasks, no session."""

import asyncio
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import agents
import authors
import odd_inputs as o
import reading

from facilitator.verify.step import Requirement, Step

ODD = """from a import half

def test_seven():
    # R1
    assert half(7) == 3

def test_huge_exact():
    # R1
    assert half(10**18 + 3) == 500000000000000001

def helper():
    raise AssertionError

def test_error():
    # R2
    try:
        half(-2)
    except ValueError:
        return
    raise AssertionError("no error")
"""
RIGHT = "def half(n):\n    if n < 0:\n        raise ValueError\n    return n // 2\n"
FLOAT = RIGHT.replace("n // 2", "int(n / 2)")
NO_ERROR = "def half(n):\n    return n // 2\n"
NEEDS = shutil.which("docker") is None


def test_only_test_functions_count() -> None:
    assert o.tests_in(ODD) == ["test_seven", "test_huge_exact", "test_error"]


def test_being_slow_with_a_huge_number_refuses_nothing() -> None:
    assert not o.refused({"test_huge_a": "timed out"})
    assert not o.refused({})
    assert o.refused({"test_huge_a": "AssertionError: "})
    assert o.refused({"test_a": "timed out"})
    assert o.refused({"test_huge_a": "timed out", "test_b": "AssertionError: "})


@pytest.mark.skipif(NEEDS, reason="needs the container")
def test_each_test_ends_by_itself_in_the_container() -> None:
    odd = ODD + "\ndef test_loop():\n    while True:\n        pass\n"
    odd += "\ndef test_leaves():\n    import os\n    os._exit(0)\n"
    names = o.tests_in(odd)

    async def three() -> list[dict[str, str]]:
        some = [{"a.py": text} for text in (FLOAT, NO_ERROR)]
        return list(await asyncio.gather(*(o.once(files, odd, names) for files in some)))

    wrong, silent = asyncio.run(three())
    assert [name for name, end in wrong.items() if end] == [
        "test_huge_exact", "test_loop", "test_leaves"
    ]  # fmt: skip
    assert wrong["test_loop"] == "timed out"
    assert wrong["test_leaves"] == "it ended without a word"
    assert "no error" in silent["test_error"]


def trial(caught: set[str]) -> Any:
    pieces = {**{name: True for name in o.known()}, "clean-1": True, "bad-1": False}
    return o.judged({name: name in caught for name in pieces}, pieces)


def test_the_trial_needs_both_known_mistakes_and_no_right_piece() -> None:
    both = {"spans-0", "clock-2"}
    assert trial(both)["passed"]
    assert trial(both)["known mistakes with huge numbers, caught"] == [0, 6]
    assert not trial({"spans-0"})["passed"]
    assert not trial(both | {"clean-1"})["passed"]
    assert trial(both | {"bad-1", "clock-right"})["passed"]


def test_no_sealed_task_is_read_before_the_trial_has_passed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(o, "KEPT", tmp_path)
    monkeypatch.setattr(authors, "session", lambda *_: pytest.fail("a session started"))
    monkeypatch.setattr(o, "tasks_of", lambda _: pytest.fail("a task was read"))
    with pytest.raises(SystemExit, match="owner decides"):
        o.write("b1")
    (tmp_path / "trial.json").write_text('{"passed": false}')
    with pytest.raises(SystemExit, match="owner decides"):
        o.write("b1")
    with pytest.raises(SystemExit):
        o.write("l1")


def test_the_two_trials_cover_every_practice_task_once() -> None:
    one, two = o.tasks_of("t1"), o.tasks_of("t2")
    assert len(one) == len(two) == 8 and not set(one) & set(two)


def test_a_session_gets_the_text_and_no_answer(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(o, "KEPT", tmp_path / "kept")
    monkeypatch.setattr(authors, "PLACE", tmp_path / "place")
    monkeypatch.setattr(authors, "BOXES", tmp_path / "boxes")
    step = Step("Halve.", (Requirement("R1", "Half of n."),))
    row = {"step": step, "before": {"a.py": "old = 1\n"}}
    monkeypatch.setattr(o, "tasks_of", lambda _: {"x": row})
    seen: list[str] = []

    def session(prompt: str, folder: Path, log: Path) -> dict[str, Any]:
        seen.extend(sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file()))
        authors.box(folder)
        return {}

    monkeypatch.setattr(authors, "session", session)
    monkeypatch.setattr(authors, "report", lambda *_: None)

    async def check(_: str) -> dict[str, Any]:
        return {}

    monkeypatch.setattr(o, "check", check)
    o.write("t1")
    assert seen == ["01/before/a.py", "01/task.json"]
    with pytest.raises(SystemExit, match="another session"):
        o.write("t1")


def batch(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, outcome: str) -> Path:
    monkeypatch.setattr(authors, "KEPT", tmp_path)
    place = tmp_path / "b1"
    for name in ("first/01", "first/02", "settled-work/02", "work"):
        (place / name).mkdir(parents=True)
    (place / "settled-work/02/checked.json").write_text(json.dumps(outcome))
    (place / "examples.json").write_text("{}")
    for task, label in (("01", "right"), ("02", "of older words")):
        row = {"task": task, "label": label, "brief": "old", "changed": True, "files": {}}
        (place / f"work/{task}.json").write_text(json.dumps(row))
    return place


def test_a_task_with_new_words_leaves_the_set(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    place = batch(monkeypatch, tmp_path, "reworded")
    o.leave(["b1"])
    assert agents.names("b1") == ["01"]
    labels = {p.name: json.loads(p.read_text())["label"] for p in (place / "work").glob("*")}
    assert labels == {"01.json": "right", "02.json": "of a dropped task"}


def test_too_many_tasks_stop_everything(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(o, "KEPT", tmp_path)
    monkeypatch.setattr(reading, "KEPT", tmp_path / "grades")
    names = [f"b1/{n:02}" for n in range(16)]
    (tmp_path / "looked.json").write_text(json.dumps({"to settle": names}))
    with pytest.raises(SystemExit, match="owner decides"):
        o.to_settle()
    (tmp_path / "looked.json").write_text(json.dumps({"to settle": names[:3]}))
    done = tmp_path / "grades" / "settled-odd-b1-00"
    done.mkdir(parents=True)
    (done / "came-of-it.json").write_text("{}")
    assert o.to_settle() == names[1:3]
