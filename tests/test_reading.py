"""The check of the grades by fresh readers, with a made-up reader. No session and no real task."""

import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import agents
import authors
import gradecheck
import reading as r

from facilitator.verify.step import Requirement, Step

Row = dict[str, Any]
PRACTICE = r.practice()


def test_the_controls_are_ten_from_ten_tasks_and_drawn_as_published() -> None:
    first = r.controls(PRACTICE, "ab", 1)
    kinds = [(grade, PRACTICE[name]["correct"]) for name, grade in first.items()]
    assert {kind: kinds.count(kind) for kind in r.CONTROLS} == r.CONTROLS
    assert len({PRACTICE[name]["task"] for name in first}) == 10
    # The first one of all is the first in the published order.
    order = sorted(PRACTICE, key=lambda n: hashlib.sha256(f"ab:1:{n}".encode()).hexdigest())
    assert next(iter(first)) == order[0]
    second = r.controls(PRACTICE, "ab", 2, first)
    assert not set(first) & set(second) and len(second) == 10
    assert r.controls(PRACTICE, "cd", 1) != first
    with pytest.raises(ValueError, match="too few"):
        r.controls(dict(list(PRACTICE.items())[:20]), "ab", 1)


@pytest.mark.parametrize(
    ("caught", "rejected", "passes"),
    [(5, 0, True), (4, 1, True), (3, 0, False), (5, 2, False)],
)
def test_the_pass_mark(caught: int, rejected: int, passes: bool) -> None:
    given = r.controls(PRACTICE, "ab", 1)
    calls = {name: PRACTICE[name]["correct"] for name in given}
    blind = [name for name, grade in given.items() if grade == "wrong"][: 5 - caught]
    strict = [name for name, grade in given.items() if grade == "right"][:rejected]
    for name in (*blind, *strict):
        calls[name] = not calls[name]
    found = r.outcome(calls, {}, given)
    assert (found["wrong grades caught"], found["right grades rejected"]) == (caught, rejected)
    assert found["passed"] is passes


@pytest.mark.parametrize("always", [True, False])
def test_a_reader_who_always_says_the_same_does_not_pass(always: bool) -> None:
    given = r.controls(PRACTICE, "ab", 1)
    assert not r.outcome(dict.fromkeys(given, always), {}, given)["passed"]


class Reader:
    """Knows the truth, and calls the pieces in `other` the other way round."""

    def __init__(self, truth: dict[str, bool]) -> None:
        self.truth, self.other = truth, set[str]()
        self.saw: list[Path] = []

    def __call__(self, prompt: str, folder: Path, log: Path) -> Row:
        verdicts = {}
        for one in sorted(folder.iterdir()):
            text = "".join(p.read_text() for p in sorted((one / "work").rglob("*.py")))
            assert {path.name for path in one.iterdir()} <= {"task.json", "before", "work"}
            told = json.loads((one / "task.json").read_text())
            assert set(told) == {"goal", "requirements"}
            assert all(set(q) == {"id", "text", "unchanged"} for q in told["requirements"])
            right = self.truth[text] != (text in self.other)
            verdicts[one.name] = {"verdict": "right" if right else "wrong", "decides": None}
        (folder / "verdicts.json").write_text(json.dumps(verdicts))
        log.write_text("")
        self.last = len(verdicts)
        return {"exit": 0}


@pytest.fixture
def reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Reader:
    """80 tasks with two pieces each, of which one is right."""
    pieces: dict[str, Row] = {}
    truth = {"".join(t for _, t in sorted(row["files"].items())): row["correct"]
             for row in PRACTICE.values()}  # fmt: skip
    for number in range(160):
        batch, task = f"b{number // 20 + 1}", f"{number // 2 % 10 + 1:02}"
        files = {"a.py": f"x = {number}\n"}
        name = f"{batch}/{task}"
        pieces[gradecheck.fingerprint(name, files)] = {
            "batch": batch, "task": task, "name": name, "files": files, "correct": number % 2 == 0,
        }  # fmt: skip
        truth[files["a.py"]] = number % 2 == 0
    found = Reader(truth)

    def fresh(name: str) -> Path:
        (tmp_path / name).mkdir()
        return tmp_path / name

    monkeypatch.setattr(r, "KEPT", tmp_path / "kept")
    monkeypatch.setattr(r, "graded", lambda: pieces)
    monkeypatch.setattr(gradecheck, "value", lambda number: f"value {number}")
    monkeypatch.setattr(agents, "brief_of", lambda *_: Step("G", (Requirement("R1", "It works."),)))
    monkeypatch.setattr(agents, "before", lambda *_: {})
    monkeypatch.setattr(authors, "fresh", fresh)
    monkeypatch.setattr(authors, "session", found)
    monkeypatch.setattr(authors, "report", lambda *_: None)
    monkeypatch.setattr(authors, "put_away", shutil.move)
    r.write_list()
    return found


def drawn(first: str, second: str | None = None) -> list[str]:
    return ["".join(r.graded()[one]["files"].values())
            for one in r.pieces_for(3 if second else 1, first, second)]  # fmt: skip


def test_no_wrong_grade(reader: Reader, capsys: pytest.CaptureFixture[str]) -> None:
    capsys.readouterr()
    r.read(1, 5)
    assert reader.last == 30 and not r.disputed(1)
    r.result()
    out = capsys.readouterr().out
    assert "the grades can be used\n" in out and '"wrong grades": 0' in out and "x = " not in out
    with pytest.raises(SystemExit, match="nothing is disputed"):
        r.read(2, 5)
    with pytest.raises(SystemExit, match="has read already"):
        r.read(1, 5)
    with pytest.raises(SystemExit, match="already"):
        r.write_list()


def test_a_piece_that_only_one_reader_rejects_is_no_wrong_grade(reader: Reader) -> None:
    reader.other = set(drawn("value 5")[:2])
    r.read(1, 5)
    assert len(r.disputed(1)) == 2
    with pytest.raises(SystemExit, match="reader 2"):
        r.result()
    reader.other = set()
    r.read(2, 5)
    assert reader.last == 12
    assert not set(r.said(1)["controls"]) & set(r.said(2)["controls"])
    r.result()
    assert r.wrong_grades() == (20, [])


def test_a_wrong_grade_leads_to_forty_more(
    reader: Reader, capsys: pytest.CaptureFixture[str]
) -> None:
    more = drawn("value 5", "value 6")
    assert len(more) == 40 and not set(more) & set(drawn("value 5"))
    reader.other = {drawn("value 5")[0], *more[:3]}
    r.read(1, 5)
    r.read(2, 5)
    with pytest.raises(SystemExit, match="40 more"):
        r.result()
    r.read(3, 5, 6)
    assert reader.last == 50
    with pytest.raises(SystemExit, match="reader 4"):
        r.result()
    reader.other = {drawn("value 5")[0], *more[:2]}
    r.read(4, 5)
    assert reader.last == 13
    r.result()  # Three wrong ones of 60 are still allowed.
    assert "once these tasks are settled" in capsys.readouterr().out
    monkey = r.said(4)
    row = monkey | {"pieces": {name: {"agrees": False} for name in monkey["pieces"]}}
    (r.folder_of(4) / "said.json").write_text(json.dumps(row))
    with pytest.raises(SystemExit, match="too many grades"):
        r.result()


def test_a_reader_who_fails_the_controls_stops_everything(reader: Reader) -> None:
    given = [name for name, grade in r.controls(PRACTICE, "value 5", 1).items() if grade == "wrong"]
    reader.other = {"".join(t for _, t in sorted(PRACTICE[name]["files"].items()))
                    for name in given[:2]}  # fmt: skip
    reader.other |= set(drawn("value 5")[:1])
    r.read(1, 5)
    assert not r.said(1)["passed"]
    with pytest.raises(SystemExit, match="owner decides"):
        r.result()
    with pytest.raises(SystemExit, match="owner decides"):
        r.read(2, 5)


def test_only_clear_grades_of_tasks_that_no_session_settled_are_listed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def write(task: str, number: int, label: str) -> None:
        path = tmp_path / "b1" / "work" / f"qwen-{task}-{number}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        row = {"task": task, "files": {"a.py": f"x = {number}\n"}, "label": label,
               "cut off": False, "ended": "finished"}  # fmt: skip
        path.write_text(json.dumps(row))

    monkeypatch.setattr(authors, "KEPT", tmp_path)
    for number, label in enumerate(("right", "wrong", "nothing done")):
        write("01", number, label)
        write("02", number, label)
    write("01", 9, "right")
    (tmp_path / "b1" / "settled-work" / "02").mkdir(parents=True)
    (tmp_path / "b1" / "settled-work" / "02" / "checked.json").write_text('"kept"')
    write("02", 5, "doubted")  # It is settled, so this stops nothing.
    found = r.graded(["b1"])
    assert sorted((row["name"], row["correct"]) for row in found.values()) == [
        ("b1/01", False), ("b1/01", True), ("b1/01", True),
    ]  # fmt: skip
    write("01", 5, "doubted")
    with pytest.raises(SystemExit, match="settle"):
        r.graded(["b1"])


def test_an_answer_that_is_not_complete_is_refused() -> None:
    numbers = {"01": "a", "02": "b"}
    good = {"1": {"verdict": "right"}, "02": {"verdict": "wrong"}}
    assert r.judged(good, numbers) == {"a": True, "b": False}
    with pytest.raises(SystemExit, match="every piece"):
        r.judged({"01": {"verdict": "right"}}, numbers)
    with pytest.raises(SystemExit, match="neither"):
        r.judged(good | {"02": {"verdict": "unsure"}}, numbers)
