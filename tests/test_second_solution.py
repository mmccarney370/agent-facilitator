import asyncio
import random
from typing import Any

import pytest

from facilitator.testing.needs import image_exists
from facilitator.verify import trials as t
from facilitator.verify.evidence import run_requirement_checks
from facilitator.verify.reviewer import NoAnswer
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
    """None stands for a case that was not run."""
    return t.Runs(
        tuple(
            tuple(
                t.Cell("not run" if text is None else "ok", text or "", (f"f({'9' * seed})",))
                for seed, text in enumerate(row)
            )
            for row in rows
        )
    )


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
    assert (opinion.state, opinion.agreed, opinion.compared) == ("differs", 4, 3)


def test_too_little_to_go_on_is_not_agreement() -> None:
    work = runs(["1", "1"])
    assert t.compare(work, []).state == "no second opinion"
    assert t.compare(work, [runs(["2", "2"])]).state == "no second opinion"
    assert t.compare(work, [runs(["1", None]), runs([None, "1"])]).state == "no second opinion"


def test_agreeing_needs_half_of_the_cases_and_differing_needs_one() -> None:
    solution = runs(["1"] * 10)
    few = t.compare(runs(["1"] * 4 + [None] * 6), [solution, solution])
    assert few.state == "no second opinion"
    assert "only 4 of 10 cases" in few.why
    assert "on 6 the work was not run" in few.why
    assert t.compare(runs(["1"] * 5 + [None] * 5), [solution, solution]).state == "agrees"
    assert t.compare(runs(["2"] + [None] * 9), [solution, solution]).state == "differs"
    # One case that may be stuck is enough to rule out agreement.
    slow = t.Runs((runs(["1"] * 9).cells[0] + (t.Cell("late", "ran out of time"),),))
    unsettled = t.compare(slow, [solution, solution])
    assert unsettled.state == "no second opinion"
    assert "ran out of time on 1 cases" in unsettled.why


@pytest.mark.parametrize(
    ("state", "after"), [("done", "unproven"), ("not_done", "not_done"), ("unproven", "unproven")]
)
def test_a_difference_only_ever_holds_back_done(state: State, after: State) -> None:
    case = t.Case(0, 1, ("fee(50000)",), "5", "0")
    verdict = Verdict(state, (), false_claim=False)
    held = with_opinion(verdict, t.Opinion(3, 10, 10, 10, (case,), (case,)))
    assert held.state == after
    if state == "done":
        assert "fee(50000)" in held.reasons[0]
        assert "The work gives 5" in held.reasons[0]
    lone, stuck = t.Opinion(1, 10), t.Opinion(3, 10, 10, 9, late=1)
    for opinion in (lone, stuck):
        held = with_opinion(verdict, opinion)
        assert held.state == after
        assert state != "done" or "no second opinion" in held.reasons[0]
    # The looser rule lets work pass that could not be compared, but never work that may be stuck.
    assert with_opinion(verdict, lone, strict=False) == verdict
    assert with_opinion(verdict, stuck, strict=False).state == after
    for nothing in (
        t.Opinion(3, 10, 10, 10, (), (case,)),
        t.Opinion(1, 10, 10, 10, (case,), (case,)),
    ):
        assert with_opinion(verdict, nothing, strict=False) == verdict


@needs_image
async def test_a_fault_at_one_exact_number_is_found_and_becomes_an_example() -> None:
    wrong, right, other = await asyncio.gather(
        *(
            t.run_trials(files, [TRIAL], NUMBERS, seeds=80, cover=True)
            for files in (WRONG, RIGHT, OTHER)
        )
    )
    # Different ways to be right agree, down to the kind of exception.
    assert t.compare(right, [other, other]).state == "agrees"
    assert "raises ValueError" in [cell.text for cell in right.cells[0]]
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
async def test_work_that_python_cannot_read_is_judged_and_differs() -> None:
    """A worker that ran out of time left a file cut off in the middle."""
    cut = {"fee.py": RIGHT["fee.py"] + "    if amount:\n"}
    good = [await t.run_trials(files, [TRIAL], NUMBERS, seeds=20) for files in (RIGHT, OTHER)]
    opinion, work = await t.judge(cut, [TRIAL], NUMBERS, good, seeds=20, cover=True)
    assert opinion.state == "differs"
    assert {case.kind for case in opinion.cases} == {"unfinished"}
    assert t.branches(cut, work) == (0, 0)


async def test_a_reply_that_cannot_be_used_is_asked_for_once_more() -> None:
    """With another seed and the same question. Whoever keeps the replies sees both."""
    seen: list[tuple[str, int]] = []

    def asks(*replies: Any) -> Any:
        left = list(replies)
        seen.clear()

        async def ask(prompt: str, schema: Any, seed: int) -> Any:
            seen.append((prompt, seed))
            reply = left.pop(0)
            if reply is None:
                raise NoAnswer
            return reply

        return ask

    cut, good = {"code": "def trial(rng"}, {"code": TRIAL}
    for first in (cut, None, {"code": "def test(rng): pass"}):
        assert await write_trial(asks(first, good), STEP, {}, 2) == TRIAL
        assert [seed for _, seed in seen] == [2, 5002]
        assert seen[0][0] == seen[1][0]
    assert await write_trial(asks(good), STEP, {}, 2) == TRIAL
    assert await write_trial(asks(cut, cut), STEP, {}, 2) is None
    assert await write_trial(asks(cut), STEP, {}, 2, again=False) is None

    def solved(code: str) -> Any:
        return {"files": [{"path": "fee.py", "code": code}]}

    for first in (solved("def fee("), None, {"files": [{"path": "other.py", "code": ""}]}):
        assert await write_solution(asks(first, solved("x = 1")), STEP, {}, 1) == {
            "fee.py": "x = 1"
        }
        assert [seed for _, seed in seen] == [1, 5001]
    assert await write_solution(asks(None, None), STEP, {}, 1) is None


@needs_image
async def test_how_a_case_went_is_told_apart() -> None:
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
        cover=True,
    )
    hows = [{cell.how for cell in row} for row in found.cells]
    assert hows[:4] == [{"late"}, {"died"}, {"ok"}, {"unstable"}]
    assert "unstable" in hows[4]  # Depends on the hash seed.
    assert hows[5:] == [{"broke"}, {"broke"}, {"ok"}]
    assert found.cells[2][0].text == "raises SystemExit"
    assert "missing" in found.cells[5][0].text
    assert found.cells[7][0] == t.Cell("ok", "[1, set('a', 'b')]", ("fine(1)",))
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
    assert found.cells[0][0].text == "[2, 2]"
    assert found.cells[0][0].calls == ("Box(3)", "Box.put('a', 1)", "Box.put()")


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
    # What the reply's wrapping leaves behind the code is dropped, and nothing else is.
    for rest in ("\n}", "\n}\n", "\n```", '\n"}', "\n\n}\n```\n"):
        assert (await write_trial(asks({"code": TRIAL + rest}), STEP, {}, 1) or "").strip() == (
            TRIAL.strip()
        )
    for bad in (TRIAL + "\n}\nx = (", "}\n" + TRIAL, TRIAL + "\nreturn }"):
        assert await write_trial(asks({"code": bad}), STEP, {}, 1) is None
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


DOUBLE = "def f(n):\n    {}\n    return n * 2\n"
ON_ZERO = "if n == 0: "
FAULTS = {
    "hangs on one input": ("while n == 0: pass", "unfinished", "did not finish"),
    "hangs on all": ("while True: pass", "unfinished", "did not finish"),
    "leaves the process": (ON_ZERO + "import os; os._exit(0)", "unfinished", "stopped before"),
    "fills the memory": (ON_ZERO + "x = 'a' * 2**33", "unfinished", "out of memory"),
    "another result each time": (ON_ZERO + "import random; return random.random()", "unstable", ""),
    "does not take the call": ("", "unfinished", "TypeError"),
    "right": ("", "", ""),
    "right but slow": (ON_ZERO + "import time; time.sleep(0.4)", "", ""),
}


@needs_image
@pytest.mark.parametrize("name", FAULTS)
async def test_work_that_gives_no_steady_result_differs(name: str) -> None:
    line, kind, text = FAULTS[name]
    code = DOUBLE.format(line)
    if name == "does not take the call":
        code = code.replace("f(n)", "f(n, m)")
    trial = "from f import f\ndef trial(rng):\n    return f(rng.randint(0, 9))\n"
    solution = await t.run_trials({"f.py": DOUBLE.format("")}, [trial], seeds=30)
    opinion, work = await t.judge(
        {"f.py": code}, [trial], [], [solution, solution], seeds=30, seconds=0.2, long=1, most=1
    )
    if not kind:
        assert (opinion.state, opinion.compared) == ("agrees", 30)
        return
    assert opinion.state == "differs"
    assert {case.kind for case in opinion.cases} == {kind}
    assert text in opinion.cases[0].work
    if "all" not in name and "call" not in name:
        # The fault does not hide the other cases.
        assert opinion.cases[0].calls == ("f(0)",)
        assert sum(cell.how == "ok" for cell in work.cells[0]) >= 18


@needs_image
async def test_a_hang_does_not_hide_another_fault() -> None:
    code = DOUBLE.format("while n == 0: pass").replace("n * 2", "n * 2 + (n == 7)")
    trial = "from f import f\ndef trial(rng):\n    return f(rng.randint(0, 9))\n"
    solution = await t.run_trials({"f.py": DOUBLE.format("")}, [trial], seeds=100)
    opinion, _ = await t.judge(
        {"f.py": code}, [trial], [], [solution, solution], seeds=100, seconds=0.2, long=1, most=1
    )
    assert {(case.calls, case.kind) for case in opinion.cases} == {
        (("f(0)",), "unfinished"),
        (("f(7)",), "result"),
    }


@needs_image
async def test_counting_branches_does_not_make_slow_code_look_stuck() -> None:
    code = "def f(n):\n    for i in range(3_000_000):\n        n += i\n    return n\n"
    trial = "from f import f\ndef trial(rng):\n    return f(rng.randint(0, 9))\n"
    found = await t.run_trials({"f.py": code}, [trial], seeds=4, seconds=1.5, cover=True)
    assert {cell.how for cell in found.cells[0]} == {"ok"}


def test_a_code_fence_around_the_whole_reply_is_dropped() -> None:
    from facilitator.verify.second import _tidy

    code = "def one():\n    return 1"
    for fence in ("```", "```python"):
        assert _tidy(f"{fence}\n{code}\n```") == code
    # Nothing else in front is taken away.
    for front in ("Here it is:", "{", "```python x"):
        with pytest.raises(SyntaxError):
            _tidy(f"{front}\n{code}\n```")
