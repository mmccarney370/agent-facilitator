"""How the sealed set is put together, on made-up tasks. No model, no container and no real task."""

import asyncio
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import agents
import authors
import gradecheck
import make_set as m
import sealed_run
import sealed_verifier as v

Row = dict[str, Any]


def piece(print_: str, *, correct: bool, source: str, **more: Any) -> Row:
    row = {"print": print_, "correct": correct, "source": source, "files": {}, "endless": False}
    return row | more


WRONG = [piece(f"w{n}", correct=False, source="qwen" if n < 3 else "planted") for n in range(6)]
RIGHT = [piece(f"r{n}", correct=True, source="gemma") for n in range(3)]
WRITTEN = [piece(f"a{n}", correct=True, source="written") for n in range(2)]


def test_the_lot_takes_three_of_each() -> None:
    seen: dict[str, int] = {}
    for number in range(600):
        rows = m.drawn([*WRONG, *RIGHT, *WRITTEN], str(number))
        assert rows == m.drawn([*WRITTEN, *RIGHT[::-1], *WRONG[::-1]], str(number))
        assert [row["correct"] for row in rows].count(False) == 3
        right = [row["source"] for row in rows if row["correct"]]
        assert sorted(right) == ["gemma", "written", "written"]
        assert [row["print"] for row in rows] == sorted(row["print"] for row in rows)
        for row in rows:
            seen[row["print"]] = seen.get(row["print"], 0) + 1
    # Three of six wrong ones, so each about 300 times. The kept place changes only the 1 lot in 20
    # that would have none of the three own mistakes.
    assert all(240 < seen[f"w{n}"] < 360 for n in range(6))
    # One of three right ones, so about 200.
    assert all(150 < seen[f"r{n}"] < 250 for n in range(3))


def test_two_places_are_kept_and_the_lot_says_which_piece_gets_them() -> None:
    many = [piece(f"p{n}", correct=False, source="planted") for n in range(20)]
    loops = [piece(f"e{n}", correct=False, source="planted", endless=True) for n in range(2)]
    mine = [piece(f"o{n}", correct=False, source="qwen") for n in range(2)]
    both = piece("b", correct=False, source="gemma", endless=True)
    seen = set()
    for number in range(100):
        rows = m.drawn([*many, *loops, *mine], str(number))
        assert len(rows) == 3
        assert any(row["endless"] for row in rows) and any(m.own_mistake(row) for row in rows)
        seen |= {row["print"] for row in rows if row["print"][0] in "eo"}
        # An endless loop of an agent's own takes one place and not two.
        rows = m.drawn([*many, both], str(number))
        assert len(rows) == 3 and [row["print"][0] for row in rows].count("p") == 2
        # A right piece that is endless by mistake never takes a place.
        assert all(row["correct"] or row["print"][0] == "p" for row in m.drawn([*many, *RIGHT], ""))
    assert seen == {"e0", "e1", "o0", "o1"}


def test_nothing_changes_where_the_lot_gives_both_by_itself() -> None:
    loop = piece("e", correct=False, source="planted", endless=True)
    rows = [*WRONG, loop]
    same = 0
    for number in range(300):
        plain = sorted(rows, key=m.lot(str(number)))[:3]
        if loop in plain and any(m.own_mistake(row) for row in plain):
            assert m.drawn(rows, str(number)) == sorted(plain, key=lambda row: str(row["print"]))
            same += 1
    assert same > 50


def test_what_a_task_does_not_have_is_not_made_up() -> None:
    assert m.drawn([WRONG[0], *WRITTEN], "x") == sorted(
        [WRONG[0], *WRITTEN], key=lambda row: row["print"]
    )
    # One author's answer was the same as an agent's: another one by an agent takes its place.
    rows = m.drawn([*RIGHT, WRITTEN[0]], "x")
    assert [row["source"] for row in rows].count("gemma") == 2 and len(rows) == 3


def test_half_of_the_agents_own_mistakes_have_to_be_finished_work() -> None:
    def said(finished: int, cut: int) -> bool:
        mine = [
            piece(str(n), correct=False, source="qwen", finished=n < finished, large=False,
                  task="t", endless=False) | {"past the examples": False}
            for n in range(finished + cut)
        ]  # fmt: skip
        return any("finished tries" in line for line in m.short(mine))

    assert not said(2, 2) and said(2, 3)


CODE = {"right": "def f(x):\n    return x + 1\n", "wrong": "def f(x):\n    return x\n"}


@pytest.fixture
def kept(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Batch b1 with two tasks and l1 with one, as the two scripts leave them."""

    def write(path: Path, text: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    needs = [{"id": "R1", "text": "f adds one.", "unchanged": False}]
    faults = [{"breaks": "R1", "kind": "limit", "endless": n == 2} for n in range(3)]
    for batch, tasks in (("b1", ("01", "02")), ("l1", ("01",))):
        for task in tasks:
            first, second = (tmp_path / batch / who / task for who in ("first", "second"))
            about = {"name": "adds", "goal": "Write a.py.", "requirements": needs, "wrong": faults}
            write(first / "task.json", json.dumps(about))
            write(first / "before" / "b.py", "OLD = 1\n")
            for folder in (first, second):
                write(folder / "tests.py", "")
            write(first / "right" / "a.py", CODE["right"])
            write(second / "right" / "a.py", CODE["right"].replace("x + 1", "1 + x"))
            write(first / "wrong-1" / "a.py", CODE["wrong"])  # Qwen makes the same mistake.
            write(first / "wrong-2" / "a.py", "# ONLY tests-a REFUSES\n")
            write(first / "wrong-3" / "a.py", "while True:\n    pass\n")
            for number, (who, text, label) in enumerate([
                ("qwen", "# The same.\n" + CODE["wrong"], "wrong"), ("gemma", "x = (", "wrong"),
                ("gemma", "f = (1).__add__\n", "right"), ("gemma", "", "nothing done"),
            ]):  # fmt: skip
                row = {"agent": who, "task": task, "files": {"a.py": text, "b.py": "OLD = 1\n"},
                       "label": label, "cut off": number == 1, "ended": "finished",
                       "too slow": number == 1}  # fmt: skip
                write(tmp_path / batch / "work" / f"{who}-{task}-{number}.json", json.dumps(row))
        write(tmp_path / batch / "examples.json",
              json.dumps({task: {"R1": "assert f(1) == 2"} for task in tasks}))  # fmt: skip

    async def tried(files: dict[str, str], tests: Path) -> str:
        if "while True" in files["a.py"]:
            return "timed out"
        name = "tests-a" if "first" in tests.parts else "tests-b"
        only = "ONLY" in files["a.py"] and name not in files["a.py"]
        return "" if only or files["a.py"] == CODE["right"] else "AssertionError"

    async def outcomes(files: dict[str, str], approved: dict[str, str]) -> dict[str, str]:
        assert files["b.py"] == "OLD = 1\n"
        return dict.fromkeys(approved, "failed" if "(\n" in files["a.py"] + "\n" else "passed")

    monkeypatch.setattr(authors, "KEPT", tmp_path)
    monkeypatch.setattr(agents, "tried", tried)
    monkeypatch.setattr(agents, "outcomes", outcomes)
    monkeypatch.setattr(m, "SET", tmp_path / "set")
    monkeypatch.setattr(m, "SMALL", ("b1",))
    monkeypatch.setattr(m, "LARGE", ("l1",))
    monkeypatch.setattr(v, "SMALL_TASKS", 2)
    monkeypatch.setattr(v, "LEAST", {"wrong": 6, "correct": 6})
    monkeypatch.setattr(gradecheck, "value", lambda number: f"value {number}")
    monkeypatch.setattr(m, "LARGER", 1)
    monkeypatch.setattr(m, "LIST", tmp_path / "grades" / "larger.txt")
    return tmp_path


FIRST = gradecheck.round_at(1_800_000_000)
LATER = FIRST + 5 * 1200  # Five hours later.


def name_the_list(kept: Path, monkeypatch: pytest.MonkeyPatch, *, early: float = 3) -> None:
    """The list is made, and on GitHub so many hours before the later round."""
    asyncio.run(m.larger())
    print_ = hashlib.sha256((kept / "grades" / "larger.txt").read_bytes()).hexdigest()
    pushed = {
        "aaa": (1_700_000_000, "nothing yet"),
        "bbb": (int(gradecheck.comes_out(LATER) - early * 3600),
                f"| SHA-256 | `{print_}` |\n| Round for the larger tasks | {LATER}, at noon |"),
        "ccc": (1_900_000_000, f"{print_} | Round for the larger tasks | {LATER}, at noon |"),
    }  # fmt: skip

    def git(what: str, *args: str) -> str:
        if what == "log":
            assert "FETCH_HEAD" in args and "--reverse" in args
            return "".join(f"{name} {at}\n" for name, (at, _) in pushed.items())
        return pushed[args[0].split(":")[0]][1]

    monkeypatch.setattr(sealed_run, "fetch", lambda: None)
    monkeypatch.setattr(sealed_run, "git", git)


def test_a_whole_set_fits_the_frozen_run(kept: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name_the_list(kept, monkeypatch)
    asyncio.run(m.make(FIRST, LATER))
    tasks, key = (json.loads((kept / "set" / f"{n}.json").read_text()) for n in ("tasks", "key"))
    assert [task["name"] for task in tasks] == ["b1/01", "b1/02", "l1/01"]
    assert not v.malformed(tasks, key)
    assert [key[name]["large"] for task in tasks for name in task["work"]] == [False] * 12 + [
        True
    ] * 6
    for task in tasks:
        step = v.step_of(task)
        assert step.requirements[0].example == "assert f(1) == 2" and task["files"] == {
            "b.py": "OLD = 1\n"
        }
        # Nothing in what the verifier gets says which piece is which.
        assert set(task) == {"name", "goal", "files", "requirements", "work"}
        assert list(task["work"]) == sorted(task["work"])
        mine = {name: key[name] for name in task["work"]}
        # The author's fault that one set of tests accepts is left out, and what both the author
        # and an agent wrote is there once, as the agent's.
        wrong = sorted(row["source"] for row in mine.values() if not row["correct"])
        assert wrong == ["gemma", "planted", "qwen"]
        assert sorted(row["source"] for row in mine.values() if row["correct"]) == [
            "gemma", "written", "written",
        ]  # fmt: skip
        for name, row in mine.items():
            text = task["work"][name]["a.py"]
            # A time limit ended it, whoever wrote it.
            assert row["endless"] == ("while True" in text or "x = (" in text)
            assert row["past the examples"] == ("x = (" not in text)
            if row["source"] == "gemma" and not row["correct"]:
                assert row["finished"] is False
            assert (row.get("breaks") == "R1") == (row["source"] == "planted")
    with pytest.raises(SystemExit, match="already"):
        asyncio.run(m.make(FIRST, LATER))


def test_a_set_that_falls_short_is_not_written(kept: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name_the_list(kept, monkeypatch)
    monkeypatch.setattr(v, "LEAST", {"wrong": 7})
    with pytest.raises(SystemExit, match="wrong: 6 of 7"):
        asyncio.run(m.make(FIRST, LATER))
    assert not (kept / "set").exists()


@pytest.mark.parametrize(
    ("label", "why"), [("doubted", "settle"), (None, "grade all"), ("right", "right and as wrong")]
)
def test_nothing_is_drawn_from_work_without_a_clear_grade(
    kept: Path, label: str | None, why: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    name_the_list(kept, monkeypatch)
    path = kept / "b1" / "work" / "qwen-01-0.json"
    path.write_text(json.dumps(json.loads(path.read_text()) | {"label": label}))
    with pytest.raises(SystemExit, match=why):
        asyncio.run(m.make(FIRST, LATER))


def test_the_rehearsal_prints_counts_and_writes_nothing(
    kept: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    asyncio.run(m.odds())
    said = capsys.readouterr().out
    assert '"nothing": 2000' in said and "adds one" not in said and "def f" not in said
    assert not (kept / "set").exists()


# The larger tasks have a value of their own


def test_each_size_is_drawn_by_its_own_round(kept: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name_the_list(kept, monkeypatch)
    seen: list[tuple[str, str]] = []
    drawn = m.drawn

    def spy(rows: list[Row], value: str) -> list[Row]:
        seen.append((value, rows[0]["print"]))
        return drawn(rows, value)

    monkeypatch.setattr(m, "drawn", spy)
    asyncio.run(m.make(FIRST, LATER))
    key = json.loads((kept / "set" / "key.json").read_text())
    assert sorted(value for value, _ in seen) == [f"value {FIRST}"] * 2 + [f"value {LATER}"]
    assert {value for value, piece in seen if key.get(piece, {}).get("large")} <= {f"value {LATER}"}
    large = {p.split()[0] for p in (kept / "grades" / "larger.txt").read_text().splitlines()[1:]}
    assert {piece for value, piece in seen if value == f"value {LATER}"} <= large


def test_the_list_holds_all_that_the_lot_looks_at(
    kept: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    asyncio.run(m.larger())
    said = json.loads(capsys.readouterr().out)
    word, *rows = (kept / "grades" / "larger.txt").read_text().splitlines()
    assert len(word) == 32 and said["pieces"] == len(rows) == 6 and said["right"] == 3
    assert {row.split()[1] for row in rows} == {"l1/01"}
    assert sorted(row.split()[2] for row in rows) == [
        "right:gemma", "right:written", "right:written",
        "wrong:gemma:endless", "wrong:planted:endless", "wrong:qwen",
    ]  # fmt: skip
    with pytest.raises(SystemExit, match="does not change"):
        asyncio.run(m.larger())


def test_no_draw_if_another_list_was_published(kept: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    name_the_list(kept, monkeypatch)
    path = kept / "grades" / "larger.txt"  # The same pieces, under a new random word.
    path.write_text("\n".join(["0" * 32, *path.read_text().splitlines()[1:]]) + "\n")
    with pytest.raises(SystemExit, match="not on GitHub"):
        asyncio.run(m.make(FIRST, LATER))
    assert not (kept / "set").exists()


def test_no_list_before_all_larger_tasks_are_there(
    kept: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(m, "LARGER", 12)
    with pytest.raises(SystemExit, match="1 larger tasks are there, and the plan has 12"):
        asyncio.run(m.larger())


def test_no_draw_without_the_list_or_if_a_piece_changed(
    kept: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with pytest.raises(SystemExit, match="not what is there now"):
        asyncio.run(m.make(FIRST, LATER))
    name_the_list(kept, monkeypatch)
    path = kept / "l1" / "work" / "qwen-01-0.json"
    row = json.loads(path.read_text())
    row["files"]["a.py"] += "y = 1\n"
    path.write_text(json.dumps(row))
    with pytest.raises(SystemExit, match="not what is there now"):
        asyncio.run(m.make(FIRST, LATER))
    assert not (kept / "set").exists()


@pytest.mark.parametrize(
    ("early", "later", "why"),
    [(1.9, LATER, "came too late"), (3, LATER + 1, "not on GitHub"), (3, FIRST, "a later round")],
)
def test_no_draw_by_a_round_that_was_not_named_in_time(
    kept: Path, monkeypatch: pytest.MonkeyPatch, early: float, later: int, why: str
) -> None:
    name_the_list(kept, monkeypatch, early=early)
    with pytest.raises(SystemExit, match=why):
        asyncio.run(m.make(FIRST, later))
    assert not (kept / "set").exists()
