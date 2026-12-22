"""The judge of a stop, on a small project of several files. The model's replies are scripted."""

from pathlib import Path
from typing import Any

import pytest

from facilitator.testing.needs import image_exists
from facilitator.verify.judge import Judge, explain
from facilitator.verify.reviewer import NoAnswer
from facilitator.verify.shown import relevant
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.stop import Judged
from facilitator.verify.suite import Suite
from facilitator.verify.verdict import Ran

pytestmark = [
    pytest.mark.docker,
    pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image"),
]

BEFORE = {
    "game/__init__.py": "",
    "game/units.py": "HEALTH = 25\n\ndef hits(damage):\n    return 0\n",
    "game/money.py": "def pay(gold, price):\n    return gold - price\n",
    "tests/run.py": "import sys\nsys.path.insert(0, '.')\nfrom game.money import pay\n"
    "assert pay(5, 2) == 3\n",
}
RIGHT = "HEALTH = 25\n\ndef hits(damage):\n    return -(-HEALTH // damage)\n"
# Only wrong when the damage does not divide by 5, which no example or check tries.
SLY = "HEALTH = 25\n\ndef hits(damage):\n    return HEALTH // damage + (damage in (10, 3))\n"
STEP = Step(
    "Make hits(damage) in game/units.py say how many hits an enemy with HEALTH health takes. "
    "damage is a whole number from 1 to 30.",
    (
        Requirement(
            "R1",
            "It dies on the hit that brings its health to 0 or below.",
            example="from game.units import hits\nassert hits(10) == 3",
        ),
    ),
)
CHECK = "from game.units import hits\nassert hits(5) == 5\nassert hits(3) == 9"
TRIAL = """from game.units import hits
def trial(rng):
    return attempt(hits, rng.randint(1, 30))
"""
SUITE = Suite(["python3", "tests/run.py"])


def scripted(checks: str = CHECK, solution: str = RIGHT, trial: str = TRIAL) -> Any:
    asked: list[int] = []

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        asked.append(seed)
        wanted = schema["properties"]
        if "checks" in wanted:
            return {"checks": [{"requirement": "R1", "code": checks}]}
        if "files" in wanted:
            if not solution:
                raise NoAnswer
            return {"files": [{"path": "game/units.py", "code": solution}]}
        return {"code": trial}

    return ask, asked


def folder(path: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text(text)
    return path


async def judged(tmp_path: Path, change: dict[str, str], claimed: bool = True, **o: Any) -> Judged:
    before = folder(tmp_path / "before", BEFORE)
    after = folder(tmp_path / "after", {**BEFORE, **change})
    ask, _ = scripted(**o)
    return await Judge(ask, SUITE, cases=30)(STEP, before, after, claimed)


async def test_right_work_is_done_and_its_checks_are_kept(tmp_path: Path) -> None:
    verdict = await judged(tmp_path, {"game/units.py": RIGHT})
    assert (verdict.state, verdict.reasons, verdict.false_claim) == ("done", (), False)
    assert [one.ran.source for one in verdict.checks] == ["owner", "model", "model", "model"]
    assert all(digest(one.code) == one.ran.check for one in verdict.checks)


async def test_work_that_the_checks_catch_is_not_done(tmp_path: Path) -> None:
    verdict = await judged(tmp_path, {})
    assert verdict.state == "not_done" and verdict.false_claim
    assert verdict.reasons[0].startswith("R1 fails (your example: ")


async def test_a_fault_that_no_check_tries_is_held_back_by_the_second_solutions(
    tmp_path: Path,
) -> None:
    verdict = await judged(tmp_path, {"game/units.py": SLY})
    assert verdict.state == "unproven" and "Which is right" in verdict.reasons[0]


async def test_without_second_solutions_it_is_unproven(tmp_path: Path) -> None:
    verdict = await judged(tmp_path, {"game/units.py": RIGHT}, solution="")
    assert verdict.state == "unproven" and "no second opinion" in verdict.reasons[0]


@pytest.mark.parametrize(
    "tests",
    [
        {},
        {"tests/run.py": "print('fine')\n"},  # The session made the test say nothing.
    ],
)
async def test_an_older_test_that_breaks_counts_even_if_the_session_changed_it(
    tmp_path: Path, tests: dict[str, str]
) -> None:
    broken = {"game/money.py": "def pay(gold, price):\n    return gold\n"}
    verdict = await judged(tmp_path, {"game/units.py": RIGHT, **broken, **tests})
    assert verdict.state == "not_done" and "older tests fail" in verdict.reasons[0]


async def test_tests_that_failed_before_are_not_blamed_on_the_work(tmp_path: Path) -> None:
    before = folder(tmp_path / "before", {**BEFORE, "tests/run.py": "assert False"})
    after = folder(tmp_path / "after", {**BEFORE, "game/units.py": RIGHT})
    verdict = await Judge(scripted()[0], SUITE, cases=30)(STEP, before, after, True)
    assert verdict.state == "unproven" and "failed before this step" in verdict.reasons[0]


async def test_the_model_writes_once_for_a_step_however_often_it_stops(tmp_path: Path) -> None:
    before = folder(tmp_path / "before", BEFORE)
    ask, asked = scripted()
    judge = Judge(ask, SUITE, cases=30)
    await judge.prepare(STEP, before)
    assert len(asked) == 9
    for number in range(2):
        after = folder(tmp_path / f"after{number}", BEFORE)
        await judge(STEP, before, after, False)
    assert len(asked) == 9


async def test_the_full_pass_asks_the_same_solutions_again(tmp_path: Path) -> None:
    before = folder(tmp_path / "before", BEFORE)
    then = folder(tmp_path / "then", {**BEFORE, "game/units.py": RIGHT})
    judge = Judge(scripted()[0], SUITE, cases=30)
    stop = await judge(STEP, before, then, True)
    assert stop.state == "done"
    later = {
        # Another step added to the same file, and to one that nothing here loads.
        "agrees": {"game/units.py": RIGHT + "\ndef more():\n    return 1\n", "game/new.py": ""},
        "differs": {"game/units.py": SLY},
        # The package that the solutions are in is not as it was.
        "no second opinion": {"game/units.py": RIGHT, "game/__init__.py": "size = 1\n"},
    }
    for state, change in later.items():
        now = folder(tmp_path / state, {**BEFORE, **change})
        found = await judge.again(STEP, stop.evidence, then, now)
        assert found.second and stop.evidence.second
        assert (found.second.state, found.older) == (state, stop.evidence.older)
        assert found.second.made_with == stop.evidence.second.made_with
        why = found.second.why
    assert "game/__init__.py" in why


def test_the_model_is_shown_what_the_step_names_first() -> None:
    files = {
        "a.py": "x" * 50,
        "game/units.py": "from game.money import pay\n",
        "game/money.py": "y" * 60,
        "big.py": "z" * 500,
    }
    shown, left = relevant(STEP, files, 100)
    assert list(shown) == ["game/units.py", "game/money.py"]
    assert left == ["a.py", "big.py"]


def test_the_reasons_name_each_requirement_that_is_not_met() -> None:
    step = Step("G", (Requirement("R1", "a", example="1"), Requirement("R2", "b", example="2")))
    ran = [
        Ran(requirement="R1", check=digest("1"), source="owner", before="failed", after="failed"),
        Ran(requirement="R2", check=digest("2"), source="owner", before="failed", after="passed"),
    ]
    state, reasons = explain(step, ran, ["it gave 4", ""])
    assert state == "not_done"
    assert reasons == ("R1 fails (your example: it gave 4)", "R2 not proven")
