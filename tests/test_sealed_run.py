"""The scoring and the locks of the sealed run, on made-up verdicts. No model is involved.

What each made-up verifier must get was worked out from the plan in the experiment's README.
"""

import asyncio
import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

EXPERIMENT = Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"
sys.path.append(str(EXPERIMENT))

import sealed_run as s  # noqa: E402

Row = dict[str, Any]
# How many wrong pieces the small tasks have: 380 in all.
SIZES = [1] * 20 + [2] * 30 + [3] * 100
SETUP: dict[str, Row] = {"prompts": {"checks": "a"}, "settings": {"seeds": [1, 2, 3]}}


@pytest.fixture
def place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty set, with a frozen setup that needs no server."""
    here, there = tmp_path / "here", tmp_path / "set"
    here.mkdir()
    there.mkdir()
    monkeypatch.setattr(s, "HERE", here)
    monkeypatch.setattr(s, "SET", there)
    monkeypatch.setattr(s, "code_prints", lambda: {"code.py": "b"})
    monkeypatch.setattr(sys, "path", [str(EXPERIMENT), *sys.path])

    async def setup(_: object) -> Row:
        now: Row = json.loads(json.dumps(SETUP))
        return now | {"code": s.code_prints()}

    async def at_once(*_: object) -> None:
        pass

    monkeypatch.setattr(s, "setup", setup)
    monkeypatch.setattr(s, "give_way", at_once)
    monkeypatch.setattr(s, "quiet", at_once)
    monkeypatch.setattr(os, "nice", lambda _: 0)
    # A busy machine would make it compare again, as it should.
    monkeypatch.setattr(os, "getloadavg", lambda: (0.0, 0.0, 0.0))
    asyncio.run(s.freeze(write_it=True))
    return there


def make(place: Path, sizes: list[int] = SIZES, large: int = 0) -> Row:
    """A set like the planned one: half own mistakes, some past the examples, some loops."""
    tasks, key = [], dict[str, Row]()
    for number, size in enumerate([*sizes, *[3] * large]):
        name, work = f"t{number:03}", {}
        for i in range(size + 3):
            piece = f"{name}-{'w' if i < size else 'c'}{i}"
            work[piece] = {"a.py": f"# {piece}"}
            own = (len(key) + i) % 5 < 3
            key[piece] = {
                "task": name, "correct": i >= size, "large": number >= len(sizes),
                "source": ("qwen" if number % 2 else "gemma") if own else "planted",
                "endless": i == 0 and number % 10 == 0, "past the examples": number % 4 == 0,
            }  # fmt: skip
        needs = [{"id": "R1", "text": "It works.", "example": "assert True"}]
        tasks.append({"name": name, "files": {}, "goal": "G", "requirements": needs, "work": work})
    (place / "tasks.json").write_text(json.dumps(tasks))
    (place / "key.json").write_text(json.dumps(key))
    return key


def finish(place: Path, verdict: Callable[[str], str]) -> None:
    """Write a result for each task, with these verdicts under every rule."""
    (place / "results").mkdir()
    for task in s.read("tasks.json"):
        work = {
            name: {"states": dict.fromkeys(s.RULES, verdict(name)), "example fails": False}
            for name in task["work"]
        }
        row = {"task": task["name"], "work": work, "fingerprints": s.fingerprints()}
        (place / "results" / f"{task['name']}.json").write_text(json.dumps(row))


def told(place: Path, capsys: Any, missed: set[str], correct: str = "done", held: int = 0) -> str:
    """What the score says if exactly `missed` are called done and `held` correct are not."""
    key = s.read("key.json")
    lost = {name for name in [n for n in key if key[n]["correct"]][:held]}

    def verdict(name: str) -> str:
        if key[name]["correct"]:
            return "unproven" if name in lost else correct
        return "done" if name in missed else "not_done"

    finish(place, verdict)
    capsys.readouterr()
    s.score()
    return str(capsys.readouterr().out)


def wrong_of(key: Row, size: int) -> list[list[str]]:
    """The wrong pieces of each small task that has this many."""
    tasks: dict[str, list[str]] = {}
    for name, piece in key.items():
        if not piece["correct"] and not piece["large"]:
            tasks.setdefault(piece["task"], []).append(name)
    return [names for names in tasks.values() if len(names) == size]


def stake(*tasks: tuple[int, int, int]) -> float:
    """By hand, from the plan: how many tasks, with so many wrong and so many missed pieces."""
    money = 1.0
    for number, wrong, missed in tasks:
        money *= (1 + 0.9 * (0.05 * wrong - missed) / 2.85) ** number
    return money


def test_a_perfect_verifier_is_confirmed(place: Path, capsys: Any) -> None:
    make(place)
    s.seal()
    said = told(place, capsys, set())
    grew = stake((20, 1, 0), (30, 2, 0), (100, 3, 0))
    assert f"the stake grew to {grew:.1f} " in said
    assert "| strict, all | 380 | 380 | 0 | 0 |" in said
    assert "The verifier is CONFIRMED" in said


def test_one_that_misses_1_in_100_is_confirmed(place: Path, capsys: Any) -> None:
    key = make(place)
    s.seal()
    said = told(place, capsys, {names[0] for names in wrong_of(key, 3)[:4]})
    grew = stake((20, 1, 0), (30, 2, 0), (96, 3, 0), (4, 3, 1))
    assert grew > 20
    assert f"the stake grew to {grew:.1f} " in said
    assert "| strict, all | 380 | 376 | 0 | 4 |" in said
    assert "The verifier is CONFIRMED" in said


def test_one_that_misses_1_in_20_is_not_confirmed(place: Path, capsys: Any) -> None:
    key = make(place)
    s.seal()
    said = told(place, capsys, {names[0] for names in wrong_of(key, 3)[:19]})
    assert "by piece, surely under 1 in 20 wrong called done: NO" in said
    assert "has to reach 20: NO" in said
    assert "The verifier is NOT CONFIRMED" in said


@pytest.mark.parametrize("lost, confirmed", [(1, True), (2, False)])
def test_lost_tasks(place: Path, capsys: Any, lost: int, confirmed: bool) -> None:
    """One costs nine tenths of the stake, which a perfect rest can bear. Two do not pass."""
    key = make(place)
    s.seal()
    said = told(place, capsys, {name for names in wrong_of(key, 3)[:lost] for name in names})
    grew = stake((20, 1, 0), (30, 2, 0), (100 - lost, 3, 0), (lost, 3, 3))
    assert (grew >= 20) == confirmed
    assert f"the stake grew to {grew:.1f} " in said
    # By piece alone, both would pass.
    assert "by piece, surely under 1 in 20 wrong called done: yes" in said
    assert ("The verifier is CONFIRMED" in said) == confirmed


def test_one_miss_in_a_task_with_a_single_wrong_piece_does_not_decide(
    place: Path, capsys: Any
) -> None:
    key = make(place)
    s.seal()
    said = told(place, capsys, set(wrong_of(key, 1)[0]))
    grew = stake((19, 1, 0), (1, 1, 1), (30, 2, 0), (100, 3, 0))
    assert f"the stake grew to {grew:.1f} " in said
    assert "The verifier is CONFIRMED" in said


def test_too_few_pieces_are_not_sealed_and_never_confirmed(place: Path, capsys: Any) -> None:
    make(place, [2] * 150)
    with pytest.raises(SystemExit, match="wrong: 300 of 375"):
        s.seal()
    # Even if somebody sealed it by hand and nothing was missed.
    (s.HERE / "set.json").write_text(json.dumps({"fingerprints": s.fingerprints()}))
    said = told(place, capsys, set())
    assert "the wrong pieces that the plan asks for: NO" in said
    assert "The verifier is NOT CONFIRMED" in said


def test_too_many_correct_pieces_held_back_or_rejected(place: Path, capsys: Any) -> None:
    make(place)
    s.seal()
    # 450 are correct. Half of them may be held back, and no more.
    said = told(place, capsys, set(), held=226)
    assert "at least half of the correct ones called done: NO" in said
    assert "The verifier is NOT CONFIRMED" in said
    for path in (place / "results").iterdir():
        path.unlink()
    (place / "results").rmdir()
    assert "The verifier is CONFIRMED" in told(place, capsys, set(), held=225)


def test_correct_pieces_rejected(place: Path, capsys: Any) -> None:
    make(place)
    s.seal()
    said = told(place, capsys, set(), correct="not_done", held=404)
    assert "at most 1 in 10 correct ones rejected: NO" in said


def test_calling_everything_unproven_is_not_confirmed(place: Path, capsys: Any) -> None:
    make(place)
    s.seal()
    finish(place, lambda name: "unproven")
    s.score()
    said = capsys.readouterr().out
    assert "at least half of the wrong ones caught: NO" in said
    assert "The verifier is NOT CONFIRMED" in said


def test_the_larger_tasks_do_not_count_for_the_claim(place: Path, capsys: Any) -> None:
    key = make(place, large=12)
    s.seal()
    said = told(place, capsys, {n for n in key if key[n]["large"] and not key[n]["correct"]})
    assert "| strict, all | 380 | 380 | 0 | 0 |" in said
    assert "| strict, all | 36 | 0 | 0 | 36 |" in said
    assert "The verifier is CONFIRMED" in said


@pytest.mark.parametrize(
    "change, says",
    [
        (lambda one: one.update({"source": "planted"}), "it has to be half"),
        (lambda one: one.update({"past the examples": False}), "past the examples: 0 of 40"),
        (lambda one: one.update({"endless": False}), "loop tasks: 0 of 10"),
        (lambda one: one.update({"source": "qwen"}), "fewer than two agents"),
        (lambda one: one.update({"correct": False}), "too many pieces"),
        (lambda one: one.update({"task": "other"}), "the key names another task"),
    ],
)
def test_only_a_set_as_planned_is_sealed(
    place: Path, change: Callable[[Row], None], says: str
) -> None:
    key = make(place)
    for one in key.values():
        change(one)
    (place / "key.json").write_text(json.dumps(key))
    with pytest.raises(SystemExit, match=says):
        s.seal()
    assert not (s.HERE / "set.json").exists()


# The locks


def fake(monkeypatch: pytest.MonkeyPatch, stop_at: str = "") -> list[str]:
    """The model and the containers, replaced. Says which tasks were worked on."""
    seen: list[str] = []

    async def write(*_: object) -> Row:
        return {}

    async def verify(task: Row, _: Row) -> Row:
        seen.append(task["name"])
        if task["name"] == stop_at:
            raise KeyboardInterrupt
        states = {n: dict.fromkeys(s.RULES, "done" if "-c" in n else "not_done")
                  for n in task["work"]}  # fmt: skip
        return {n: {"states": one, "example fails": True} for n, one in states.items()}

    monkeypatch.setattr(s, "write", write)
    monkeypatch.setattr(s, "verify", verify)
    return seen


def test_a_killed_run_goes_on_after_the_last_finished_task(
    place: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    make(place)
    s.seal()
    first = fake(monkeypatch, stop_at="t003")
    with pytest.raises(KeyboardInterrupt):
        asyncio.run(s.run())
    assert first == ["t000", "t001", "t002", "t003"]
    with pytest.raises(SystemExit, match="147 tasks are not finished, so nothing is shown"):
        s.score()
    before = (place / "results" / "t000.json").read_bytes()
    second = fake(monkeypatch)
    capsys.readouterr()
    asyncio.run(s.run())
    said = capsys.readouterr().out
    assert second[0] == "t003" and len(second) == 147
    assert (place / "results" / "t000.json").read_bytes() == before
    # It only says how far it is.
    assert set(said.split()) <= {"of", "finished", "150", *map(str, range(151))}
    s.score()
    assert "The verifier is CONFIRMED" in capsys.readouterr().out


@pytest.mark.parametrize("part, name", [("prompts", "checks"), ("settings", "seeds")])
def test_a_changed_prompt_or_setting_is_refused(
    place: Path, monkeypatch: pytest.MonkeyPatch, part: str, name: str
) -> None:
    make(place)
    s.seal()
    seen = fake(monkeypatch)
    monkeypatch.setitem(SETUP[part], name, "other")
    with pytest.raises(SystemExit, match=f"/{part}/{name}"):
        asyncio.run(s.run())
    assert seen == []


@pytest.mark.parametrize("file", ["key.json", "tasks.json"])
def test_a_change_to_the_sealed_set_is_refused(
    place: Path, monkeypatch: pytest.MonkeyPatch, file: str
) -> None:
    key = make(place)
    s.seal()
    seen = fake(monkeypatch)
    asyncio.run(s.run())
    seen.clear()
    if file == "key.json":
        first = next(iter(key.values()))
        first["correct"] = not first["correct"]  # One label.
        (place / file).write_text(json.dumps(key))
    else:
        (place / file).write_text((place / file).read_text().replace("It works.", "It runs.", 1))
    with pytest.raises(SystemExit, match=f"{file} is not the sealed one"):
        asyncio.run(s.run())
    with pytest.raises(SystemExit, match=f"{file} is not the sealed one"):
        s.score()
    assert seen == []


def test_changed_scoring_code_or_a_result_from_elsewhere_is_refused(
    place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make(place)
    s.seal()
    fake(monkeypatch)
    asyncio.run(s.run())
    path = place / "results" / "t007.json"
    row = json.loads(path.read_text())
    path.write_text(json.dumps(row | {"fingerprints": {}}))
    with pytest.raises(SystemExit, match="t007 is from another set or setup"):
        s.score()
    monkeypatch.setattr(s, "code_prints", lambda: {"code.py": "changed"})
    with pytest.raises(SystemExit, match=r"/code/code\.py"):
        s.score()


def test_it_is_frozen_and_sealed_only_once(place: Path) -> None:
    make(place)
    s.seal()
    with pytest.raises(SystemExit, match="sealed already"):
        s.seal()
    with pytest.raises(SystemExit, match="frozen already"):
        asyncio.run(s.freeze(write_it=True))


def test_an_overloaded_comparison_is_done_again(monkeypatch: pytest.MonkeyPatch) -> None:
    loads, runs = iter([5.0, 99.0, 5.0]), []
    now = [0.0]

    async def quiet() -> None:
        now[0] = next(loads)

    async def compare() -> int:
        runs.append(1)
        return len(runs)

    monkeypatch.setattr(s, "quiet", quiet)
    monkeypatch.setattr(os, "getloadavg", lambda: (now[0], 0, 0))
    monkeypatch.setattr(os, "cpu_count", lambda: 32)
    assert asyncio.run(s.undisturbed(compare)) == (1, [5.0])
    assert asyncio.run(s.undisturbed(compare)) == (3, [99.0, 5.0])
