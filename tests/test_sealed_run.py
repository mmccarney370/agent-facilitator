"""The scoring and the locks of the sealed run, on made-up verdicts. No model is involved.

What each made-up verifier must get was worked out from the plan in the experiment's README.
"""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import aiohttp
import pytest

EXPERIMENT = Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"
sys.path.append(str(EXPERIMENT))

import sealed_run as s  # noqa: E402
import sealed_verifier as v  # noqa: E402

from facilitator.verify import evidence, trials  # noqa: E402

Row = dict[str, Any]
# How many wrong pieces the small tasks have: 380 in all.
SIZES = [1] * 20 + [2] * 30 + [3] * 100
GITHUB: dict[str, list[str]] = {}
SETUP: dict[str, Row] = {"prompts": {"checks": "a"}, "settings": {"seeds": [1, 2, 3]}}


@pytest.fixture
def place(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """An empty set, with a frozen setup that needs no server."""
    here, there = tmp_path / "here", tmp_path / "set"
    here.mkdir()
    there.mkdir()
    monkeypatch.setattr(v, "HERE", here)
    monkeypatch.setattr(s, "SET", there)
    monkeypatch.setattr(s, "SERVER_LOG", tmp_path / "server.log")
    (tmp_path / "server.log").write_text("")
    monkeypatch.setattr(v, "code_prints", lambda: {"code.py": "b"})
    schedule = tmp_path / "sealed_run.py"
    schedule.write_text("# The schedule.\n")
    monkeypatch.setattr(s, "__file__", str(schedule))

    async def setup(_: object) -> Row:
        now: Row = json.loads(json.dumps(SETUP))
        return now | {"code": v.code_prints()}

    async def at_once(*_: object) -> None:
        pass

    async def undisturbed(compare: Any, *_: object) -> tuple[Any, list[str]]:
        return await compare(), []

    monkeypatch.setattr(v, "setup", setup)
    for name in ("healthy", "give_way", "calm"):
        monkeypatch.setattr(s, name, at_once)
    monkeypatch.setattr(s, "undisturbed", undisturbed)
    monkeypatch.setattr(os, "nice", lambda _: 0)
    monkeypatch.setattr(s, "said", lambda *_: "a line of the log")
    monkeypatch.setattr(s, "ollama", lambda *_, **__: None)
    # What is on GitHub: all that was written here, and each published list of hashes.
    monkeypatch.setattr(s, "fetch", lambda: None)
    monkeypatch.setattr(
        s, "pushed", lambda name: GITHUB[name] if name in GITHUB else [(here / name).read_text()]
    )
    GITHUB.clear()
    GITHUB["hashes.json"] = []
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
    """Write a result for each task, with these verdicts under every rule, and push the hashes."""
    for number, task in enumerate(s.read("tasks.json"), 1):
        work = {
            name: {"states": dict.fromkeys(v.RULES, verdict(name)), "example fails": False}
            for name in task["work"]
        }
        s.result(number).parent.mkdir(exist_ok=True)
        s.save(number, {"task": task["name"], "work": work, "fingerprints": s.fingerprints()})
    push()


def push() -> None:
    s.publish(v.HERE)
    GITHUB["hashes.json"].insert(0, (v.HERE / "hashes.json").read_text())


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


def clear(place: Path) -> None:
    shutil.rmtree(place / "results")
    (v.HERE / "hashes.json").unlink()
    GITHUB["hashes.json"].clear()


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
    (v.HERE / "set.json").write_text(json.dumps({"fingerprints": s.fingerprints()}))
    said = told(place, capsys, set())
    assert "the pieces that the plan asks for: NO" in said
    assert "The verifier is NOT CONFIRMED" in said


def test_too_many_correct_pieces_held_back_or_rejected(place: Path, capsys: Any) -> None:
    make(place)
    s.seal()
    # 450 are correct. Half of them may be held back, and no more.
    said = told(place, capsys, set(), held=226)
    assert "at least half of the correct ones called done: NO" in said
    assert "The verifier is NOT CONFIRMED" in said
    clear(place)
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
    assert not (v.HERE / "set.json").exists()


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
        states = {n: dict.fromkeys(v.RULES, "done" if "-c" in n else "not_done")
                  for n in task["work"]}  # fmt: skip
        return {n: {"states": one, "example fails": True} for n, one in states.items()}

    monkeypatch.setattr(v, "write", write)
    monkeypatch.setattr(v, "verify", verify)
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
    before = s.result(1).read_bytes()
    second = fake(monkeypatch)
    capsys.readouterr()
    asyncio.run(s.run())
    said = capsys.readouterr().out
    assert second[0] == "t003" and len(second) == 147
    assert s.result(1).read_bytes() == before
    # It only says how far it is.
    assert set(said.split()) <= {"of", "finished", "150", *map(str, range(151))}
    with pytest.raises(SystemExit, match="not the ones whose hashes are on GitHub"):
        s.score()
    push()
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


def test_a_result_edited_by_hand_is_refused(place: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make(place)
    s.seal()
    fake(monkeypatch)
    asyncio.run(s.run())
    push()
    whole, listed = s.result(7).read_text(), (place / "hashes.json").read_text()
    edited = whole.replace('"done"', '"unproven"', 1)
    assert edited != whole
    s.result(7).write_text(edited)
    for stage in (s.score, lambda: asyncio.run(s.run()), lambda: s.publish(v.HERE)):
        with pytest.raises(SystemExit, match="result 7 is not as it was saved"):
            stage()
    # The hash beside it is edited too. What was pushed still says otherwise.
    (place / "hashes.json").write_text(listed.replace(v.sha(whole), v.sha(edited)))
    with pytest.raises(SystemExit, match="not the ones whose hashes are on GitHub"):
        s.score()
    with pytest.raises(SystemExit, match="result 7 is not the one that was published"):
        s.publish(v.HERE)
    # And the list on GitHub. Its earlier version is still there.
    GITHUB["hashes.json"].insert(0, (place / "hashes.json").read_text())
    with pytest.raises(SystemExit, match="on GitHub was changed afterwards"):
        s.score()


def test_changed_scoring_code_or_a_result_from_elsewhere_is_refused(
    place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make(place)
    s.seal()
    fake(monkeypatch)
    asyncio.run(s.run())
    row = json.loads(s.result(8).read_text())
    s.save(8, row | {"fingerprints": {}})
    push()
    with pytest.raises(SystemExit, match="t007 is from another set or setup"):
        s.score()
    monkeypatch.setattr(v, "code_prints", lambda: {"code.py": "changed"})
    with pytest.raises(SystemExit, match=r"/code/code\.py"):
        s.score()


def test_only_a_pushed_setup_and_set_are_run(place: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make(place)
    s.seal()
    seen = fake(monkeypatch)
    GITHUB["set.json"] = []
    with pytest.raises(SystemExit, match=r"set\.json is not on GitHub"):
        asyncio.run(s.run())
    assert seen == []


def test_it_is_frozen_and_sealed_only_once(place: Path) -> None:
    make(place)
    s.seal()
    with pytest.raises(SystemExit, match="sealed already"):
        s.seal()
    with pytest.raises(SystemExit, match="frozen already"):
        asyncio.run(s.freeze(write_it=True))


def test_the_setup_is_checked_before_and_after_every_task(
    place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make(place)
    s.seal()
    seen = fake(monkeypatch)
    real = v.verify

    async def verify(task: Row, written: Row) -> Row:
        if task["name"] == "t002":
            monkeypatch.setitem(SETUP["prompts"], "checks", "changed while it ran")
        return await real(task, written)

    monkeypatch.setattr(v, "verify", verify)
    with pytest.raises(SystemExit, match="/prompts/checks"):
        asyncio.run(s.run())
    assert seen == ["t000", "t001", "t002"]
    assert s.result(2).exists() and not s.result(3).exists()


def test_no_task_starts_after_a_change(place: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make(place)
    s.seal()
    seen = fake(monkeypatch)
    real = s.save

    def save(number: int, row: Row) -> None:
        real(number, row)
        if number == 2:
            monkeypatch.setitem(SETUP["prompts"], "checks", "changed between two tasks")

    monkeypatch.setattr(s, "save", save)
    with pytest.raises(SystemExit, match="/prompts/checks"):
        asyncio.run(s.run())
    assert seen == ["t000", "t001"]


def test_the_schedule_can_be_repaired_by_a_published_note_and_finished_tasks_stay(
    place: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    make(place)
    s.seal()
    fake(monkeypatch, stop_at="t003")
    with pytest.raises(KeyboardInterrupt):
        asyncio.run(s.run())
    before = [s.result(number).read_bytes() for number in (1, 2, 3)]
    schedule = Path(s.__file__)
    schedule.write_text("# The schedule.\n# Waits longer.\n")
    seen = fake(monkeypatch)
    with pytest.raises(SystemExit, match="changed without a note"):
        asyncio.run(s.run())
    s.repair("It did not wait long enough.")
    note = json.loads((v.HERE / "repairs.json").read_text())[0]
    assert note["why"] and "+# Waits longer.\n" in note["change"]
    GITHUB["repairs.json"] = []
    with pytest.raises(SystemExit, match=r"repairs\.json is not on GitHub"):
        asyncio.run(s.run())
    assert seen == []
    del GITHUB["repairs.json"]
    asyncio.run(s.run())
    assert seen[0] == "t003" and len(seen) == 147
    assert [s.result(number).read_bytes() for number in (1, 2, 3)] == before
    push()
    capsys.readouterr()
    s.score()
    assert "The verifier is CONFIRMED" in capsys.readouterr().out
    # A note that does not show the real change is refused.
    (v.HERE / "repairs.json").write_text(json.dumps([note | {"change": "a comment"}]))
    with pytest.raises(SystemExit, match="do not follow from the frozen file"):
        s.score()


def test_a_note_cannot_repair_the_verifier(place: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    make(place)
    s.seal()
    fake(monkeypatch)
    monkeypatch.setattr(v, "code_prints", lambda: {"code.py": "changed"})
    with pytest.raises(SystemExit, match="nothing was changed"):
        s.repair("The verifier was wrong.")
    with pytest.raises(SystemExit, match=r"/code/code\.py"):
        asyncio.run(s.run())


def breaking(monkeypatch: pytest.MonkeyPatch, broken: set[str], error: Exception) -> list[str]:
    seen = fake(monkeypatch)
    real = v.verify

    async def verify(task: Row, written: Row) -> Row:
        found = await real(task, written)
        if task["name"] in broken:
            raise error
        return found

    monkeypatch.setattr(v, "verify", verify)
    return seen


@pytest.mark.parametrize("many, confirmed", [(3, True), (4, False)])
def test_a_task_that_breaks_the_verifier_is_unproven_after_two_tries(
    place: Path, monkeypatch: pytest.MonkeyPatch, capsys: Any, many: int, confirmed: bool
) -> None:
    make(place)
    s.seal()
    names = {f"t{number:03}" for number in range(100, 100 + many)}
    seen = breaking(monkeypatch, names, ValueError("a secret of the task"))
    asyncio.run(s.run())
    said = capsys.readouterr().out
    assert "secret" not in said and "150 of 150 finished" in said
    assert len(seen) == 150 + many and seen.count("t100") == 2
    push()
    capsys.readouterr()
    s.score()
    said = capsys.readouterr().out
    assert f"It could not judge {', '.join(sorted(names))}." in said
    assert f"at most 3 tasks that it could not judge: {'yes' if confirmed else 'NO'}" in said
    assert f"| strict | 450 | 0 | {3 * many} | {450 - 3 * many} |" in said
    assert ("The verifier is CONFIRMED" in said) == confirmed


def test_tries_are_remembered_when_the_run_is_stopped(
    place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make(place)
    s.seal()
    ends = iter([ValueError("broke once"), KeyboardInterrupt()])

    async def verify(*_: object) -> Row:
        raise next(ends)

    seen = fake(monkeypatch)
    monkeypatch.setattr(v, "verify", verify)
    with pytest.raises(KeyboardInterrupt):
        asyncio.run(s.run())
    seen = breaking(monkeypatch, {"t000"}, ValueError("again"))
    asyncio.run(s.run())
    assert seen.count("t000") == 1
    assert len(json.loads(s.result(1).read_text())["lost"]) == 2


def test_a_server_that_is_down_costs_a_task_no_try(
    place: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    make(place)
    s.seal()
    left = [3]
    seen = fake(monkeypatch)
    real = v.verify

    async def verify(task: Row, written: Row) -> Row:
        if left[0] and task["name"] == "t001":
            left[0] -= 1
            raise aiohttp.ClientConnectionError
        return await real(task, written)

    async def nap(self: s.Waiting, reason: str, seconds: float = 15) -> None:
        self.add(reason, seconds)

    monkeypatch.setattr(v, "verify", verify)
    monkeypatch.setattr(s.Waiting, "nap", nap)
    asyncio.run(s.run())
    row = json.loads(s.result(2).read_text())
    assert "lost" not in row and row["waited"] == {"the model server or Docker failed": 180}
    assert not (place / "tries").exists() and len(seen) == 150


# Correct pieces


def test_a_set_without_correct_pieces_is_not_sealed_and_never_confirmed(
    place: Path, capsys: Any
) -> None:
    make(place)
    tasks, key = s.read("tasks.json"), s.read("key.json")
    for task in tasks:
        task["work"] = {name: one for name, one in task["work"].items() if not key[name]["correct"]}
    (place / "tasks.json").write_text(json.dumps(tasks))
    key = {name: one for name, one in key.items() if not one["correct"]}
    (place / "key.json").write_text(json.dumps(key))
    with pytest.raises(SystemExit, match="correct: 0 of 400"):
        s.seal()
    (v.HERE / "set.json").write_text(json.dumps({"fingerprints": s.fingerprints()}))
    assert "The verifier is NOT CONFIRMED" in told(place, capsys, set())


def test_enough_correct_pieces_have_to_be_by_agents(place: Path) -> None:
    key = make(place)
    own = [one for one in key.values() if one["correct"] and one["source"] != "planted"]
    for one in own[74:]:
        one["source"] = "written"
    (place / "key.json").write_text(json.dumps(key))
    with pytest.raises(SystemExit, match="correct by an agent: 74 of 75"):
        s.seal()
    own[74]["source"] = "gemma"
    (place / "key.json").write_text(json.dumps(key))
    s.seal()


# Which code is fingerprinted


def copy_of_the_code(to: Path) -> Path:
    root = EXPERIMENT.parents[1]
    shutil.copytree(root / "src", to / "src", ignore=shutil.ignore_patterns("__pycache__"))
    folder = to / "experiments" / EXPERIMENT.name
    folder.mkdir(parents=True)
    for name in ("sealed_run.py", "sealed_verifier.py", "chance.py"):
        shutil.copy(EXPERIMENT / name, folder)
    return folder


def prints_from(folder: Path, source: Path) -> subprocess.CompletedProcess[str]:
    code = "import json, sealed_run as s; print(json.dumps(s.v.code_prints()))"
    env = {**os.environ, "PYTHONPATH": str(source)}
    return subprocess.run(
        [sys.executable, "-c", code], cwd=folder, env=env, capture_output=True, text=True
    )


def test_the_code_that_runs_is_what_is_fingerprinted(tmp_path: Path) -> None:
    folder = copy_of_the_code(tmp_path / "copy")
    own = tmp_path / "copy" / "src"
    first = prints_from(folder, own)
    prints = json.loads(first.stdout)
    for name in ("agents/process.py", "workspace/snapshots.py", "verify/trials.py", "core/bars.py"):
        assert f"src/facilitator/{name}" in prints
    here = f"experiments/{EXPERIMENT.name}"
    assert f"{here}/sealed_verifier.py" in prints and f"{here}/chance.py" in prints
    # The part that may be repaired is not in there. It has a fingerprint of its own.
    assert f"{here}/sealed_run.py" not in prints
    # The review's case: the copy is fingerprinted, and the code of the main folder runs.
    second = prints_from(folder, EXPERIMENT.parents[1] / "src")
    assert second.returncode == 1 and "is outside of" in second.stderr
    path = own / "facilitator" / "agents" / "process.py"
    path.write_text(path.read_text() + "\n")
    third = json.loads(prints_from(folder, own).stdout)
    assert {name for name in prints if prints[name] != third[name]} == {
        "src/facilitator/agents/process.py"
    }


def test_the_list_on_github_is_read_from_every_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def git(*args: str) -> None:
        who = ("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false")
        subprocess.run(["git", "-C", str(work), *who, *args], check=True, capture_output=True)

    work, far = tmp_path / "work", tmp_path / "far.git"
    (work / "e").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "--bare", str(far)], check=True)
    git("init", "-q", "-b", "main")
    git("remote", "add", "origin", str(far))
    for text in ("one", "two"):
        (work / "e" / "hashes.json").write_text(text)
        git("add", ".")
        git("commit", "-q", "-m", text)
    git("push", "-q", "origin", "main")
    (work / "e" / "hashes.json").write_text("not pushed")
    git("commit", "-qam", "three")
    monkeypatch.setattr(v, "ROOT", work)
    monkeypatch.setattr(v, "HERE", work / "e")
    s.fetch()
    assert s.pushed("hashes.json") == ["two", "one"]
    assert s.pushed("other.json") == []


# Giving way


@pytest.fixture
def machine(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Row:
    """A machine with nothing else to do. Each test makes something of it short."""
    now: Row = {"memory": 50.0, "share": 0.1, "card": [], "docker": "1", "kernel": "", "posts": 0}
    ticks = [0, 0]
    real = asyncio.sleep

    def processor_time() -> tuple[int, int]:
        ticks[0] += round(1000 * now["share"])
        ticks[1] += 1000
        return ticks[0], ticks[1]

    async def unload(_: object) -> None:
        now["posts"] += 1

    async def sleep(_: float) -> None:
        await real(0)
        now["clock"] = now.get("clock", 0) + 1
        if "each" in now:
            now["each"](now["clock"])

    def said(*command: str) -> str:
        if command[0] == "systemctl":
            return str(now["docker"])
        return "" if "systemd-oomd" in command else str(now["kernel"])

    monkeypatch.setattr(s, "SET", tmp_path)
    monkeypatch.setattr(s, "free_memory", lambda: now["memory"])
    monkeypatch.setattr(s, "processor_time", processor_time)
    monkeypatch.setattr(s, "unload", unload)
    monkeypatch.setattr(s, "said", said)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    monkeypatch.setattr(s, "nvidia", lambda q: now["card"] if "apps" in q else ["50"])
    return now


def compared(machine: Row, spoil: Callable[[], None], mend: Callable[[], None]) -> tuple[Any, Row]:
    """The first comparison is spoiled, and the second is not. Gives what counts and what waited."""
    runs: list[int] = []
    waiting = s.Waiting()

    async def compare() -> int:
        runs.append(1)
        mine = len(runs)
        if mine == 1:
            spoil()
        for _ in range(40):
            await asyncio.sleep(1)
        return mine

    async def nap(self: s.Waiting, reason: str, seconds: float = 15) -> None:
        self.add(reason, seconds)
        mend()

    pytest.MonkeyPatch().setattr(s.Waiting, "nap", nap)
    found = asyncio.run(s.undisturbed(compare, None, waiting))  # type: ignore[arg-type]
    return found, dict(waiting.reasons)


MEMCG = "oom-kill:constraint=CONSTRAINT_MEMCG,nodemask=(null)"
WHOLE = "oom-kill:constraint=CONSTRAINT_NONE,nodemask=(null)"


@pytest.mark.parametrize(
    "what, bad, good, reason",
    [
        ("memory", 7.9, 50.0, "memory"),
        ("share", 0.97, 0.1, "the processors are busy"),
        ("kernel", f"{MEMCG}\n{WHOLE}", "", "memory"),
        ("docker", "2", "2", "Docker"),
    ],
)
def test_a_disturbed_comparison_is_repeated_and_never_counts(
    machine: Row, monkeypatch: pytest.MonkeyPatch, what: str, bad: Any, good: Any, reason: str
) -> None:
    monkeypatch.setattr(s.Waiting, "nap", s.Waiting.nap)  # So that it is put back afterwards.
    found, waited = compared(
        machine, lambda: machine.update({what: bad}), lambda: machine.update({what: good})
    )
    assert found == (2, [reason])
    assert reason in waited


@pytest.mark.parametrize("what, value", [("memory", 12.0), ("share", 0.6), ("kernel", MEMCG)])
def test_what_our_own_containers_can_cause_is_no_disturbance(
    machine: Row, monkeypatch: pytest.MonkeyPatch, what: str, value: Any
) -> None:
    """All 12 GB, some processors, and work that ran into the limit of its own container."""
    monkeypatch.setattr(s.Waiting, "nap", s.Waiting.nap)
    found, _ = compared(machine, lambda: machine.update({what: value}), lambda: None)
    assert found == (1, [])


def test_it_never_accepts_a_disturbed_comparison_and_tells_the_owner(
    machine: Row, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: Any
) -> None:
    told: list[Any] = []
    monkeypatch.setattr(s, "alert", told.append)
    runs: list[int] = []

    async def compare() -> int:
        runs.append(1)
        machine["memory"] = 5.0 if len(runs) < 60 else 50.0
        for _ in range(5):
            await asyncio.sleep(1)
        return len(runs)

    async def nap(self: s.Waiting, reason: str, seconds: float = 15) -> None:
        self.add(reason, 900)
        machine["memory"] = 50.0

    monkeypatch.setattr(s.Waiting, "nap", nap)
    waiting = s.Waiting()
    waiting.begin(12)
    found, why = asyncio.run(s.undisturbed(compare, None, waiting))  # type: ignore[arg-type]
    assert found == 60 and why == ["memory"] * 59
    # 59 quarters of an hour: after 6 hours and after 12.
    assert len(told) == 2
    assert told[0].startswith("task 12 has waited 6.0 hours: memory 6.0 h")
    assert json.loads((tmp_path / "status.json").read_text())["waits for"] == "memory"


def test_a_container_that_docker_cannot_start_is_no_fault_of_the_work(
    machine: Row, monkeypatch: pytest.MonkeyPatch
) -> None:
    codes = iter([125, 0, 0])
    others: list[str] = []

    async def real(*_: object) -> tuple[int, str]:
        return next(codes), "out"

    async def other() -> None:
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            others.append("stopped")
            raise

    async def compare() -> list[Any]:
        run = asyncio.create_task(vars(evidence)["_run"]())
        beside = asyncio.create_task(other())
        found = [await run, await vars(trials)["_run"]()]
        beside.cancel()
        return found

    monkeypatch.setattr(evidence, "_run", real)
    monkeypatch.setattr(trials, "_run", real)
    found, why = asyncio.run(s.undisturbed(compare, None, s.Waiting()))  # type: ignore[arg-type]
    assert found == [(0, "out"), (0, "out")] and why == ["Docker"]
    # Nothing of the first comparison goes on beside the second.
    assert others == ["stopped", "stopped"]
    assert vars(evidence)["_run"] is real


@pytest.mark.parametrize("card, memory", [(["agent-facilitator/llama"], 9.0), ([], 23.0)])
def test_the_model_gives_its_memory_back_and_waits_for_room(
    machine: Row, card: list[str], memory: float
) -> None:
    machine |= {"card": card, "memory": memory}

    def each(clock: int) -> None:
        machine["card"] = []  # It was unloaded.
        machine["memory"] = 23.0 if clock < 3 else 24.0

    machine["each"] = each
    asyncio.run(s.give_way(None, s.Waiting()))  # type: ignore[arg-type]
    assert machine["clock"] == 3 and machine["posts"] == 1


def test_the_model_stays_while_there_is_enough_memory(machine: Row) -> None:
    machine |= {"card": ["agent-facilitator/llama"], "memory": 10.0}
    asyncio.run(s.give_way(None, s.Waiting()))  # type: ignore[arg-type]
    assert machine["posts"] == 0 and "clock" not in machine


def test_no_test_sends_a_notice_to_the_desktop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(s, "SET", tmp_path)
    s.alert("only a test")
    found = shutil.which("notify-send")
    assert found and "notices-" in found
    assert "Sealed run only a test" in Path(found).with_name("sent.txt").read_text()
    real = "/usr/bin/notify-send"
    if Path(real).exists():  # And it cannot get through by its full name.
        assert subprocess.run([real, "a test"], capture_output=True, timeout=30).returncode != 0
