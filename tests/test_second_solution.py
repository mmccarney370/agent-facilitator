import asyncio
import random
from typing import Any

import pytest

from facilitator.testing.needs import image_exists
from facilitator.verify import trials as t
from facilitator.verify.evidence import run_requirement_checks
from facilitator.verify.second import meets_examples, with_opinion, write_solution, write_trial
from facilitator.verify.step import Requirement, Step
from facilitator.verify.verdict import State, Verdict

needs_image = pytest.mark.skipif(not image_exists(), reason="needs the sandbox image")

scope: dict[str, Any] = {}
exec(t._HELPERS, scope)
show, Edges = scope["show"], scope["Edges"]

FEE = """def fee(amount):
    if amount < 0:
        raise ValueError(amount)
    if amount {sign} 50000:
        return 0
    return 5
"""
RIGHT = {"fee.py": FEE.format(sign=">=")}
WRONG = {"fee.py": FEE.format(sign=">")}
# Right too, but built in another way.
OTHER = {
    "fee.py": """class Negative(ValueError):
    pass


def fee(amount):
    if amount < 0:
        raise Negative("no")
    return 5.0 * (amount < 50000)
"""
}
TRIAL = """from fee import fee

def trial(rng):
    return attempt(fee, rng.randint(-100000, 1000000))
"""
STEP = Step("Write fee(amount) in fee.py.", (Requirement("R1", "From 50000 on the fee is 0."),))
NUMBERS = t.numbers_in(STEP.brief(), [])


def runs(*rows: list[str | None]) -> t.Runs:
    calls = tuple(tuple((f"f({'9' * seed})",) for seed in range(len(row))) for row in rows)
    return t.Runs(tuple(map(tuple, rows)), calls)


def test_random_numbers_seek_the_ends_and_the_numbers_of_the_task() -> None:
    assert {49999, 50000, 50001} <= set(NUMBERS)
    rng = Edges(1)
    rng.numbers = NUMBERS
    drawn = [rng.randint(0, 10**6) for _ in range(300)]
    assert {0, 10**6, 49999, 50000, 50001} <= set(drawn)
    assert len(set(drawn)) > 100  # And ordinary ones.
    assert all(0 <= rng.randint(0, 3) <= 3 for _ in range(300))
    assert {rng.choice("abc") for _ in range(100)} == set("abc")
    plain = random.Random(1)
    assert 50000 not in [plain.randint(0, 10**6) for _ in range(300)]


def test_numbers_come_from_the_text_and_the_code() -> None:
    found = t.numbers_in("R1. Up to 3.5 or -2, as in v7x.", ["x = 400\nname = '9'\nflag = True"])
    assert found == [-3, -2, -1, 2.5, 3.5, 4.5, 399, 400, 401]


@pytest.mark.parametrize(
    ("one", "two", "same"),
    [
        (1, 1.0, True),
        (0.1 + 0.2, 0.3, True),
        ({"a": 1, "b": 2}, {"b": 2, "a": 1}, True),
        ({3, 1}, {1, 3}, True),
        ([1, 2], (1, 2), False),
        (True, 1, False),
        ("1", 1, False),
        (None, "None", False),
    ],
)
def test_values_are_shown_alike_only_when_they_are_alike(one: Any, two: Any, same: bool) -> None:
    assert (show(one) == show(two)) is same


def test_only_two_that_agree_count_against_the_work() -> None:
    work = runs(["1", "1", "1", None, "1", "1"])
    opinion = t.compare(
        work,
        [
            runs(["1", "2", "2", "2", "2", None]),
            runs(["1", "2", "1", "2", "3", "2"]),
            runs(["1", "1", "1", "2", "4", None]),
        ],
    )
    # Seed 2 has one that differs, 4 has three that all differ, 3 has no result from the work.
    assert [case.seed for case in opinion.cases] == [1]
    assert {case.seed for case in opinion.any_one} == {1, 2, 4, 5}
    assert (opinion.state, opinion.compared) == ("differs", 3)


def test_too_little_to_go_on_is_not_agreement() -> None:
    work = runs(["1", "1"])
    assert t.compare(work, []).state == "no second opinion"
    assert t.compare(work, [runs(["2", "2"])]).state == "no second opinion"
    assert t.compare(work, [runs(["1", None]), runs([None, "1"])]).state == "no second opinion"
    assert t.compare(work, [runs(["1", None]), runs(["1", None])]).state == "agrees"


@pytest.mark.parametrize(
    ("state", "after"), [("done", "unproven"), ("not_done", "not_done"), ("unproven", "unproven")]
)
def test_a_difference_only_ever_holds_back_done(state: State, after: State) -> None:
    case = t.Case(0, 1, ("fee(50000)",), "5", "0")
    verdict = Verdict(state, (), false_claim=False)
    held = with_opinion(verdict, t.Opinion(3, 10, (case,), (case,)))
    assert held.state == after
    if state == "done":
        assert "fee(50000)" in held.reasons[0]
        assert "The work gives 5" in held.reasons[0]
    for nothing in (t.Opinion(3, 10, (), (case,)), t.Opinion(1, 10, (case,), (case,))):
        assert with_opinion(verdict, nothing) == verdict


@needs_image
async def test_a_fault_at_one_exact_number_is_found_and_becomes_an_example() -> None:
    wrong, right, other = await asyncio.gather(
        *(t.run_trials(files, [TRIAL], NUMBERS, seeds=80) for files in (WRONG, RIGHT, OTHER))
    )
    # Different ways to be right agree, down to the kind of exception.
    assert t.compare(right, [other, other]).state == "agrees"
    assert "raises ValueError" in right.results[0]
    opinion = t.compare(wrong, [right, other])
    assert {case.calls for case in opinion.cases} == {("fee(50000)",)}
    case = opinion.cases[0]
    assert (case.work, case.others) == ("5", "0")
    assert t.branches(WRONG, wrong) == (4, 4)
    example = t.settled(case, TRIAL, NUMBERS, "R1", case.others)
    outcomes = [
        (await run_requirement_checks(files, [example]))[0].outcome
        for files in (RIGHT, OTHER, WRONG)
    ]
    assert outcomes == ["passed", "passed", "failed"]


@needs_image
async def test_what_says_nothing_is_left_out() -> None:
    files = {
        "odd.py": """import os, random, sys, time

def hang():
    time.sleep(60)

def leave():
    os._exit(0)

def shout():
    print("[[fake]]")
    return sys.exit(0)

def dice():
    return random.random()

def order():
    return list({"a", "b", "c", "d", "e", "f", "g"})

def fine(n):
    if n > 5:
        return "big"
    return [len({1, n}), {"b", "a"}]
"""
    }
    call = "import odd\ndef trial(rng):\n    return "
    found = await t.run_trials(
        files,
        [
            call + "odd.hang()",
            call + "odd.leave()",
            call + "odd.shout()",
            call + "odd.dice()",
            call + "odd.order()",
            call + "odd.missing()",
            call + "attempt(odd.fine)",
            call + "odd.fine(1)",
        ],
        seeds=8,
        seconds=0.3,
    )
    nothing = (None,) * 8
    assert found.results[0] == nothing  # Out of time.
    assert found.results[1] == nothing  # Left before it answered.
    assert found.results[2] == ("raises SystemExit",) * 8
    assert found.results[3] == nothing  # Another answer each time.
    assert None in found.results[4]  # Depends on the hash seed.
    assert found.results[5] == nothing  # The trial is wrong, not the code.
    assert found.results[6] == nothing
    assert found.results[7] == ("[1, set('a', 'b')]",) * 8
    assert found.calls[7][0] == ("fine(1)",)
    assert t.branches(files, found) == (1, 2)


@needs_image
async def test_calls_on_an_object_are_listed_in_order() -> None:
    files = {
        "box.py": """class Box:
    def __init__(self, size):
        self.size, self.held = size, []

    def put(self, *things):
        self._check()
        self.held.extend(things)
        return len(self.held)

    def _check(self):
        pass
"""
    }
    trial = (
        "from box import Box\ndef trial(rng):\n    b = Box(3)\n    return [b.put('a', 1), b.put()]"
    )
    found = await t.run_trials(files, [trial], seeds=1)
    assert found.results == (("[2, 2]",),)
    assert found.calls[0][0] == ("Box(3)", "Box.put('a', 1)", "Box.put()")


def asks(reply: dict[str, Any]) -> Any:
    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        assert "From 50000 on" in prompt
        return reply

    return ask


async def test_a_second_solution_may_only_write_what_the_task_names() -> None:
    before = {"README.md": "Fees."}
    good = {"path": "./fee.py", "code": RIGHT["fee.py"]}
    extra = {"path": "../other.py", "code": "x = 1"}
    solution = await write_solution(asks({"files": [good, extra]}), STEP, before, 1)
    assert solution == before | RIGHT
    broken = {"path": "fee.py", "code": "def ("}
    assert await write_solution(asks({"files": [broken]}), STEP, before, 1) is None
    assert await write_solution(asks({"files": [extra]}), STEP, before, 1) is None


async def test_a_trial_must_define_trial() -> None:
    assert await write_trial(asks({"code": TRIAL}), STEP, {}, 1) == TRIAL
    assert await write_trial(asks({"code": "def test(rng): pass"}), STEP, {}, 1) is None
    assert await write_trial(asks({"code": "def trial(rng"}), STEP, {}, 1) is None


@needs_image
async def test_a_solution_that_fails_an_approved_example_is_not_used() -> None:
    case = t.Case(0, 0, (), "", "")
    example = t.settled(
        case, "from fee import fee\ndef trial(rng):\n    return fee(50000)", [], "R1", "0"
    )
    assert await meets_examples(RIGHT, [example])
    assert not await meets_examples(WRONG, [example])
