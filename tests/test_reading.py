"""The check of the grades by fresh readers, with a made-up reader. No session and no real task."""

import asyncio
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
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
PRACTICE, USABLE = r.practice(), r.usable()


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
    """110 tasks with two pieces each, of which one is right, and with an answer by each author."""
    pieces: dict[str, Row] = {}
    own: dict[str, Row] = {}
    truth = {"".join(t for _, t in sorted(row["files"].items())): row["correct"]
             for row in PRACTICE.values()}  # fmt: skip
    for number in range(220):
        batch, task = f"b{number // 20 + 1}", f"{number // 2 % 10 + 1:02}"
        files = {"a.py": f"x = {number}\n"}
        name = f"{batch}/{task}"
        pieces[gradecheck.fingerprint(name, files)] = {
            "batch": batch, "task": task, "name": name, "files": files, "correct": number % 2 == 0,
        }  # fmt: skip
        truth[files["a.py"]] = number % 2 == 0
        files = {"a.py": f"y = {number}\n"}
        own[gradecheck.fingerprint(name, files)] = {
            "batch": batch, "task": task, "name": name, "files": files, "correct": True,
            "by": f"right-{'ab'[number % 2]}",
        }  # fmt: skip
        truth[files["a.py"]] = True
    found = Reader(truth)

    def fresh(name: str) -> Path:
        (tmp_path / name).mkdir()
        return tmp_path / name

    monkeypatch.setattr(r, "KEPT", tmp_path / "kept")
    monkeypatch.setattr(r, "graded", lambda: pieces)
    monkeypatch.setattr(r, "answers", lambda: own)
    monkeypatch.setattr(gradecheck, "value", lambda number: f"value {number}")
    monkeypatch.setattr(agents, "brief_of", lambda *_: Step("G", (Requirement("R1", "It works."),)))
    monkeypatch.setattr(agents, "before", lambda *_: {})
    monkeypatch.setattr(authors, "fresh", fresh)
    monkeypatch.setattr(authors, "session", found)
    monkeypatch.setattr(authors, "report", lambda *_: None)
    monkeypatch.setattr(authors, "put_away", shutil.move)
    r.write_list()
    r.write_answers()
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


def twenty_right(first: str, second: str) -> list[str]:
    return ["".join(r.graded()[one]["files"].values()) for one in r.pieces_for(5, first, second)]


def test_twenty_more_right_grades_are_read_apart(
    reader: Reader, capsys: pytest.CaptureFixture[str]
) -> None:
    extra = r.pieces_for(5, "value 5", "value 6")
    names = {one: row["name"] for one, row in r.graded().items()}
    main = [*r.pieces_for(1, "value 5", None), *r.pieces_for(3, "value 5", "value 6")]
    assert len(extra) == 20 and all(r.graded()[one]["correct"] for one in extra)
    assert len({names[one] for one in (*main, *extra)}) == 80  # Each from a task of its own.
    # In the published order, among all that are left.
    left = [one for one, row in r.graded().items()
            if row["correct"] and names[one] not in {names[done] for done in main}]  # fmt: skip
    order = sorted(left, key=lambda one: hashlib.sha256(f"value 6:right:{one}".encode()).digest())
    assert extra == order[:20]

    texts = twenty_right("value 5", "value 6")
    reader.other = {*texts[:3], drawn("value 5")[0]}
    r.read(1, 5)
    r.read(2, 5)
    r.read(3, 5, 6)
    r.read(5, 5, 6)
    r.read(9, 5, 6)
    assert reader.last == 30 and len(r.disputed(9)) == 3
    with pytest.raises(SystemExit, match="reader 10"):
        r.result()
    reader.other = set(texts[:2])
    r.read(10, 5, 6)
    assert reader.last == 13
    capsys.readouterr()
    r.result()
    out = capsys.readouterr().out
    assert '"apart, right grades that were read": 20, "wrong": 2' in out
    assert '"read": 60, "wrong grades": 1' in out  # The two of the 20 don't count here.
    read, failed = r.by_grade()["right"]
    assert read == 20 + sum(r.graded()[one]["correct"] for one in main) and failed in (2, 3)
    assert sum(many for many, _ in r.by_grade().values()) == 80


def test_the_authors_answers_are_drawn_from_other_tasks_and_from_a_list_of_their_own(
    reader: Reader, capsys: pytest.CaptureFixture[str]
) -> None:
    given = ("value 5", "value 6")
    own, known = r.pieces_for(7, *given), r.answers()
    earlier = [
        *r.pieces_for(1, "value 5", None),
        *r.pieces_for(3, *given),
        *r.pieces_for(5, *given),
    ]
    tasks = [r.graded()[one]["name"] for one in earlier] + [known[one]["name"] for one in own]
    assert len(own) == 20 and len(set(tasks)) == len(tasks) == 100
    # In the published order, from both authors, and at most one for a task.
    left = [one for one, row in known.items() if row["name"] not in tasks[:80]]
    order = sorted(left, key=lambda one: hashlib.sha256(f"value 6:answers:{one}".encode()).digest())
    first = {known[one]["name"]: one for one in reversed(order)}
    assert own == [one for one in order if first[known[one]["name"]] == one][:20]
    assert {known[one]["by"] for one in own} == {"right-a", "right-b"}
    with pytest.raises(SystemExit, match="already"):
        r.write_answers()

    texts = [known[one]["files"]["a.py"] for one in own]
    reader.other = {*texts[:3], drawn("value 5")[0]}
    r.read(1, 5)
    r.read(2, 5)
    r.read(3, 5, 6)
    r.read(5, 5, 6)
    with pytest.raises(SystemExit, match="not complete"):
        r.read(7, 5, 6)  # The 20 more have to be read once more first.
    r.read(9, 5, 6)
    with pytest.raises(SystemExit, match="not complete"):
        r.table()
    r.read(7, 5, 6)
    assert reader.last == 30
    assert not set(r.said(7)["controls"]) & set(r.removed())
    for look in (r.result, r.table):
        with pytest.raises(SystemExit, match="reader 8"):
            look()
    reader.other = set(texts[:2])
    r.read(8, 5, 6)
    assert reader.last == 13
    used = [name for n in (1, 2, 3, 5, 7, 8, 9) for name in r.said(n)["controls"]]
    assert len(set(used)) >= 50 and not set(r.said(7)["controls"]) & set(r.said(8)["controls"])
    capsys.readouterr()
    r.result()
    out = capsys.readouterr().out
    assert '"apart, authors\' answers that were read": 20, "wrong": 2' in out
    assert '"read": 60, "wrong grades": 1' in out  # Neither check changes the 60.
    r.table()
    out = capsys.readouterr().out
    right = sum(r.graded()[one]["correct"] for one in earlier[:60])
    said_right = int(r.graded()[r.disputed(2)[0]]["correct"])
    ends = f"1 | 1 | {said_right} | {1 - said_right} | 3 |"
    assert f"| The agents' work, any grade | 60 | {right} / {60 - right} | {ends}" in out
    assert "| The agents' work, graded right | 20 | 20 / 0 | 0 | 0 | 0 | 0 | 2 |" in out
    assert "| The authors' own answers | 20 | 20 / 0 | 3 | 2 | 2 | 0 | 2 |" in out
    by = [known[one]["by"] for one in own]
    assert f"{by.count('right-a')} are by the first author and {by.count('right-b')} by" in out
    assert "y = " not in out and "b1/" not in out


def test_more_than_two_wrong_answers_of_the_authors_stop_it(reader: Reader) -> None:
    own = r.pieces_for(7, "value 5", "value 6")
    reader.other = {r.answers()[one]["files"]["a.py"] for one in own[:3]}
    r.read(5, 5, 6)
    r.read(9, 5, 6)
    r.read(7, 5, 6)
    r.read(8, 5, 6)
    assert r.by_grade() == {"right": (20, 0), "wrong": (0, 0)}  # That is about the agents' work.
    with pytest.raises(SystemExit, match="too many of the authors' answers"):
        r.result()


def test_a_reader_gets_used_controls_only_if_no_others_are_left(
    reader: Reader, monkeypatch: pytest.MonkeyPatch
) -> None:
    r.read(1, 5)
    r.read(5, 5, 6)
    kept = set(r.said(1)["controls"])
    monkeypatch.setattr(r, "usable", lambda: {n: USABLE[n] for n in USABLE if n in kept})
    r.read(9, 5, 6)
    assert set(r.said(9)["controls"]) == kept
    with pytest.raises(ValueError, match="too few"):  # Those of the reader before are never used.
        r.read(7, 5, 6)


def test_more_than_two_of_the_twenty_stop_it_and_the_first_value_decides_nothing(
    reader: Reader,
) -> None:
    reader.other = set(twenty_right("value 5", "value 6")[:3])
    with pytest.raises(SystemExit):
        r.read(5, 5)  # Without the second round.
    r.read(5, 5, 6)
    controls = r.said(5)["controls"]
    assert controls == r.controls(USABLE, "value 6", 5)
    r.read(9, 5, 6)
    assert r.said(9)["controls"] == r.controls(USABLE, "value 6", 9, controls)
    r.read(10, 5, 6)
    with pytest.raises(SystemExit, match="too many of the right grades"):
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


def failing(reader: int, value: str, used: tuple[str, ...] = ()) -> set[str]:
    """Two controls that the reader would have to miss to fail."""
    given = r.controls(USABLE, value, reader, used)
    wrong = [name for name, grade in given.items() if grade == "wrong"][:2]
    return {"".join(t for _, t in sorted(PRACTICE[n]["files"].items())) for n in wrong}


def test_after_a_failed_reader_one_new_one_reads_the_same_and_no_dispute_gets_lost(
    reader: Reader, capsys: pytest.CaptureFixture[str]
) -> None:
    texts = twenty_right("value 5", "value 6")
    with pytest.raises(SystemExit, match="has not read"):
        r.read(9, 5, 6)
    reader.other = {texts[0], texts[1]} | failing(5, "value 6")
    r.read(5, 5, 6)
    assert not r.said(5)["passed"]
    for refused in (r.result, r.settle, lambda: r.read(7, 5, 6), lambda: r.read(10, 5, 6)):
        with pytest.raises(SystemExit, match="owner decides"):
            refused()
    reader.other = {texts[1], texts[2]}
    r.read(9, 5, 6)
    assert set(r.said(9)["pieces"]) == set(r.said(5)["pieces"])
    assert not set(r.said(9)["controls"]) & {*r.said(5)["controls"], *r.removed()}
    assert len(r.disputed(9)) == 3  # One by both, and one by each of them alone.
    with pytest.raises(SystemExit, match="not complete"):
        r.read(7, 5, 6)
    reader.other = {texts[0]}  # Only the failed reader had disputed this one.
    r.read(10, 5, 6)
    assert reader.last == 13 and len(r.wrong_grades((9,))[1]) == 1
    reader.other = set()
    r.read(1, 5)
    r.read(3, 5, 6)
    r.read(7, 5, 6)
    capsys.readouterr()
    r.table()
    out = capsys.readouterr().out
    assert "| The agents' work, graded right | 20 | 20 / 0 | 3 | 1 | 1 | 0 | 2 |" in out
    assert "Reader 5 failed them" in out
    r.result()


def test_if_the_new_reader_fails_too_nothing_goes_on(reader: Reader) -> None:
    reader.other = failing(5, "value 6")
    r.read(5, 5, 6)
    reader.other = failing(9, "value 6", tuple(r.said(5)["controls"]))
    r.read(9, 5, 6)
    assert not r.said(9)["passed"]
    for refused in (r.result, r.settle, lambda: r.read(7, 5, 6), lambda: r.read(10, 5, 6)):
        with pytest.raises(SystemExit, match="owner decides"):
            refused()
    with pytest.raises(SystemExit, match="has read already"):
        r.read(9, 5, 6)


def test_the_removed_controls_exist_and_enough_are_left() -> None:
    assert {"spans-0", "clock-2", "grades-1", "grades-2", "grades-3"} <= set(r.removed())
    assert set(r.removed()) <= set(PRACTICE) and not set(r.removed()) & set(USABLE)
    assert len(USABLE) == 122 and all(r.removed().values())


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


# A task with a wrong grade: x has to be 1 and y has to be 2. Both authors forgot to test y.
TESTS, FINAL = "import a\nassert a.x == 1\n", "import a\nassert (a.x, a.y) == (1, 2)\n"
GOOD, FORGOT, BAD = "x = 1\ny = 2\n", "x = 1\ny = 0\n", "x = 0\ny = 2\n"


class Settler:
    """A made-up session that reads the text right, and notes what it was shown."""

    def __init__(self, outcome: str = "kept") -> None:
        self.outcome, self.lost = outcome, ""
        self.at_fault = ["tests-a", "tests-b"]

    def __call__(self, prompt: str, folder: Path, log: Path) -> Row:
        self.prompt, (task,) = prompt, folder.iterdir()
        self.saw = {one.name: (one / "a.py").read_text() for one in task.glob("doubted-*")}
        said = {n: "right" if text == GOOD else "wrong" for n, text in self.saw.items()}
        said.pop(self.lost, None)
        told = {"outcome": self.outcome, "at_fault": self.at_fault, "doubted": said}
        (task / "settled.json").write_text(json.dumps(told))
        (task / "final.py").write_text(FINAL)
        (task / "right").mkdir()
        (task / "right" / "a.py").write_text(GOOD)
        log.write_text("")
        return {"exit": 0}


def run_it(files: dict[str, str], tests: Path) -> str:
    with tempfile.TemporaryDirectory() as temp:
        for name, text in (files | {"tests.py": tests.read_text()}).items():
            Path(temp, name).write_text(text)
        done = subprocess.run(
            [sys.executable, "tests.py"], cwd=temp, capture_output=True, text=True
        )
    return done.stderr if done.returncode else ""


async def by_python(files: dict[str, str], tests: Path) -> str:
    """In place of the container."""
    return await asyncio.to_thread(run_it, files, tests)


@pytest.fixture
def graded_wrong(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Path]:
    """Task 01 of batch b1 with four tries. Two readers have rejected the one that forgot y."""
    monkeypatch.setattr(authors, "KEPT", tmp_path / "authors")
    monkeypatch.setattr(r, "KEPT", tmp_path / "grades")
    monkeypatch.setattr(r, "BATCHES", ("b1",))
    monkeypatch.setattr(authors, "tried", by_python)
    monkeypatch.setattr(agents, "tried", by_python)
    monkeypatch.setattr(authors, "PLACE", tmp_path / "place")
    monkeypatch.setattr(authors, "report", lambda *_: None)
    monkeypatch.setattr(authors, "put_away", shutil.move)
    here = tmp_path / "authors" / "b1"
    task = {"name": "n", "goal": "G", "requirements": [{"id": "R1", "text": "x is 1, y is 2."}]}
    for who in ("first", "second"):
        for number in ("01", "02"):
            (here / who / number / "right").mkdir(parents=True)
            (here / who / number / "right" / "a.py").write_text(GOOD + f"# {who}\n")
            (here / who / number / "task.json").write_text(json.dumps(task))
            (here / who / number / "tests.py").write_text(TESTS)
            (here / who / number / "open.json").write_text("[]")
    (here / "examples.json").write_text("{}")
    (here / "work").mkdir()
    tries = {}
    for one, number, text, label in (
        ("qwen", "01", GOOD, "right"), ("gemma", "01", FORGOT, "right"),
        ("qwen-2", "01", BAD, "wrong"), ("gemma-2", "01", BAD, "wrong"),
        ("qwen", "02", FORGOT, "right"),
    ):  # fmt: skip
        tries[f"{one}-{number}"] = path = here / "work" / f"{one}-{number}.json"
        path.write_text(json.dumps({
            "agent": one[:4], "task": number, "files": {"a.py": text}, "label": label,
            "changed": True, "brief": agents.brief_of("b1", number).brief(), "cut off": False,
            "ended": "finished",
        }))  # fmt: skip
    forgot = next(one for one, row in r.graded().items()
                  if row["files"]["a.py"] == FORGOT and row["task"] == "01")  # fmt: skip
    for reader in (1, 2):
        r.folder_of(reader).mkdir(parents=True)
        said = {"passed": True, "controls": {}, "pieces": {forgot: {"agrees": False}}}
        (r.folder_of(reader) / "said.json").write_text(json.dumps(said))
    return tries


def label(path: Path) -> str:
    return str(json.loads(path.read_text())["label"])


def test_a_wrong_grade_is_settled_from_the_text_for_all_pieces_of_its_task(
    graded_wrong: dict[str, Path], monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    settler = Settler()
    monkeypatch.setattr(authors, "session", settler)
    r.settle()
    # It sees each different piece once, also the one that both sets of tests refuse.
    assert sorted(settler.saw.values()) == sorted([GOOD, FORGOT, BAD])
    assert "Both sets can agree and still be wrong" in settler.prompt
    assert not {"reader", "rejected", "grade"} & set(
        settler.prompt.split("**In this folder,")[1].split()
    )
    assert {name: label(path) for name, path in graded_wrong.items()} == {
        "qwen-01": "right", "gemma-01": "wrong", "qwen-2-01": "wrong", "gemma-2-01": "wrong",
        "qwen-02": "right",  # Another task keeps its grade.
    }  # fmt: skip
    came = json.loads((r.KEPT / "settled-b1-01" / "came-of-it.json").read_text())
    assert came == {
        "outcome": "kept", "tries": 4, "graded before": {"right": 2, "wrong": 2},
        "and now": {"right": 1, "wrong": 3}, "grades that changed": 1, "tasks left to settle": 0,
    }  # fmt: skip
    out = capsys.readouterr().out
    assert "x is 1" not in out and "a.py" not in out
    assert r.wrong_grades()[1]  # What the readers found stays on record.
    with pytest.raises(SystemExit, match="no task with a wrong grade is left"):
        r.settle()


def test_a_wrong_grade_of_the_twenty_is_settled_as_well(
    graded_wrong: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    shutil.copytree(r.folder_of(1), r.folder_of(5))
    for reader in (1, 2):
        r.folder_of(reader).rename(r.folder_of(reader + 8))
    monkeypatch.setattr(authors, "session", Settler())
    r.settle()
    assert label(graded_wrong["gemma-01"]) == "wrong" and r.wrong_grades() == (0, [])


@pytest.fixture
def own_wrong(graded_wrong: dict[str, Path], tmp_path: Path) -> dict[str, Path]:
    """The first author's own answer to task 02 is wrong, and both sets of tests accept it."""
    (tmp_path / "authors" / "b1" / "first" / "02" / "right" / "a.py").write_text("x = 1\ny = 3\n")
    shutil.rmtree(r.KEPT)
    own = r.answers()
    # Those of task 01 are the same as an agent's piece, so they count as the agent's.
    assert {(row["task"], row["by"]) for row in own.values()} == {
        ("02", "right-a"),
        ("02", "right-b"),
    }
    # And if both authors wrote the same, up to a comment, it counts once.
    second = tmp_path / "authors" / "b1" / "second" / "02" / "right" / "a.py"
    text = second.read_text()
    second.write_text("x = 1\ny = 3\n# the same\n")
    assert [row["by"] for row in r.answers().values()] == ["right-a"]
    second.write_text(text)
    wrong = next(one for one, row in own.items() if row["by"] == "right-a")
    for reader in (7, 8):
        r.folder_of(reader).mkdir(parents=True)
        said = {"passed": True, "controls": {}, "pieces": {wrong: {"agrees": False}}}
        (r.folder_of(reader) / "said.json").write_text(json.dumps(said))
    return graded_wrong


@pytest.mark.parametrize("by_agents", [True, False])
def test_a_wrong_answer_of_an_author_is_settled_and_replaced(
    own_wrong: dict[str, Path], monkeypatch: pytest.MonkeyPatch, by_agents: bool
) -> None:
    if not by_agents:  # A task on which no agent left a graded piece is laid out all the same.
        own_wrong["qwen-02"].unlink()
    settler = Settler()
    settler.at_fault = ["tests-a", "tests-b", "right-a"]
    monkeypatch.setattr(authors, "session", settler)
    r.settle()
    assert list(settler.saw.values()) == [FORGOT] * by_agents  # The authors' stand apart.
    assert "holds for `right-a` and `right-b`" in settler.prompt.replace("\n", " ")
    answers = agents.right_answers("b1", "02")
    assert all("y = 2" in files["a.py"] for files in answers.values()) and len(answers) == 2
    if by_agents:
        assert label(own_wrong["qwen-02"]) == "wrong"
    assert label(own_wrong["gemma-01"]) == "right"  # Nobody has read that one here.
    assert not r.answers()  # A session has read this task now, so it is not drawn from any more.
    with pytest.raises(SystemExit, match="no task with a wrong grade is left"):
        r.settle()


def test_an_answer_that_fails_the_final_tests_and_is_not_named_stops_it(
    own_wrong: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(authors, "session", Settler())
    with pytest.raises(SystemExit, match=r"refuse \['right-a'\]"):
        r.settle()
    assert agents.outcome("b1", "02", "settled-work") == "never settled"
    assert label(own_wrong["qwen-02"]) == "right"


def test_a_task_that_the_text_does_not_settle_leaves_the_set(
    graded_wrong: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(authors, "session", Settler("dropped"))
    r.settle()
    assert agents.names("b1") == ["02"]
    assert {label(graded_wrong[one]) for one in ("qwen-01", "gemma-01")} == {"of a dropped task"}


def test_a_session_that_leaves_out_a_piece_changes_no_grade(
    graded_wrong: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    settler = Settler()
    settler.lost = "doubted-2"
    monkeypatch.setattr(authors, "session", settler)
    with pytest.raises(SystemExit, match="did not judge every piece"):
        r.settle()
    assert label(graded_wrong["gemma-01"]) == "right"
    assert agents.outcome("b1", "01", "settled-work") == "never settled"
