import random
from collections.abc import Sequence

import pytest

from facilitator.core.labels import labelled
from facilitator.core.trust import standing
from facilitator.testing.needs import image_exists
from facilitator.verify.evidence import Files, RequirementCheck, run_requirement_checks
from facilitator.verify.plant import (
    Judge,
    Piece,
    Planted,
    _run,
    _shown,
    faults,
    plant,
    with_stored_checks,
)
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.verdict import Ran

needs_image = pytest.mark.skipif(not image_exists(), reason="needs the sandbox image")

BEFORE = {"shop.py": "def old(a, b):\n    return a < b\n"}
WORK = (
    BEFORE["shop.py"]
    + """

def price(count, each):
    if count < 0:
        raise ValueError("count")
    total = count * each
    if count >= 10 and each > 1:
        total = total - 5
    return total
"""
)
EXAMPLE = "from shop import price\nassert price(2, 3) == 6"
STEP = Step(
    "Add a price.",
    (Requirement("R1", "price(count, each) takes 5 off from 10 pieces on.", example=EXAMPLE),),
)
TRIAL = """from shop import price
def trial(rng):
    return attempt(price, rng.randint(-2, 20), rng.randint(0, 5))"""
PIECE = Piece(STEP, BEFORE, {"shop.py": WORK, "test_shop.py": "assert 1 < 2\n"}, (TRIAL,))
GOOD = (
    "from shop import price\nassert price(10, 2) == 15 and price(9, 2) == 18\n"
    "assert price(10, 1) == 10 and price(0, 1) == 0\nraises(ValueError, price, -1, 0)",
    "from shop import price\nassert price(10, 2) == 15 and price(9, 3) == 27\n"
    "assert price(20, 1) == 20 and price(0, 2) == 0\nraises(ValueError, price, -1, 0)",
)
WEAK = ("from shop import price\nassert price(3, 3) == 9", "from shop import price\nprice(1, 1)")


async def passes(files: Files) -> bool:
    return True


def checks(codes: Sequence[str]) -> Judge:
    every = [EXAMPLE, *codes]
    ran = [
        Ran(
            requirement="R1", check=digest(code), source="model" if at else "owner", group=at,
            before="crashed", after="passed",
        )
        for at, code in enumerate(every)
    ]  # fmt: skip
    return with_stored_checks(ran, {digest(code): code for code in every}, None)


def test_faults_are_only_put_where_the_step_wrote() -> None:
    found = faults(BEFORE, PIECE.after)
    assert {fault.file for fault in found} == {"shop.py"}  # Never in a test.
    assert min(fault.line for fault in found) >= 5
    for fault in found:
        compile(fault.code, fault.file, "exec")
        changed = zip(WORK.splitlines(), fault.code.splitlines(), strict=False)
        assert next(at for at, (a, b) in enumerate(changed, 1) if a != b) == fault.line
    assert {fault.kind for fault in found} == {
        "limit off by one", "and for or", "wrong operation", "wrong number", "missing check",
    }  # fmt: skip


def test_text_around_a_fault_stays_as_it_was() -> None:
    text = 'def f(x):\n    # é\n    return ("é", x + 1)  # sum\n'
    (one,) = [fault for fault in faults({}, {"a.py": text}) if fault.kind == "wrong operation"]
    assert one.code == text.replace("x + 1", "(x - 1)")
    assert str(one) == "a.py:3, wrong operation: x + 1 became x - 1"


def test_a_check_in_an_elif_can_go_missing_too() -> None:
    text = (
        "def f(x):\n    if x:\n        y = 1\n    elif x is None:\n        return 2\n    return y\n"
    )
    (one,) = [fault for fault in faults({}, {"a.py": text}) if fault.kind == "missing check"]
    assert one.code == "def f(x):\n    if x:\n        y = 1\n    pass\n    return y\n"


def test_a_change_that_would_not_be_python_is_left_out() -> None:
    text = "f = lambda x: x\nif f(1): raise ValueError\n"
    assert all(compile(fault.code, "a.py", "exec") for fault in faults({}, {"a.py": text}))


def test_a_planted_fault_counts_apart_from_real_stops() -> None:
    fault = faults(BEFORE, PIECE.after)[0]
    noticed = Planted(STEP, fault, "the project's own tests fail", "not_done").record("p1", "v1")
    past = Planted(STEP, fault, "price(1, 1) gave 1", "not_done", "code").record("p2", "v1")
    now = standing(labelled([noticed, past], "v1"), confirmed=True)
    assert (now.planted.judged, now.planted.caught, now.real.judged) == (2, 1, 0)
    assert (now.past.judged, now.past.missed, now.waiting) == (1, 1, 1)


@needs_image
async def test_good_checks_notice_the_faults_and_weak_ones_do_not() -> None:
    good, out = await plant([PIECE], [checks(GOOD)], passes, 6, random.Random(1), cases=60)
    weak, same = await plant([PIECE], [checks(WEAK)], passes, 6, random.Random(1), cases=60)
    assert [one.fault for one in good] == [one.fault for one in weak]
    assert out == same
    assert len({one.fault for one in good}) == 6
    assert "done" not in {one.verdict for one in good}
    past = [one for one in weak if one.example]
    assert len(past) >= 3
    assert all("price(" in one.shown and "Now: " in one.shown for one in past)
    assert {one.verdict for one in past} == {"done"}
    # The case is a fair example: the work passes it, and the changed copy does not.
    check = [RequirementCheck("R1", past[0].example)]
    changed = {**PIECE.after, "shop.py": past[0].fault.code}
    for files, outcome in ((PIECE.after, "passed"), (changed, "failed")):
        assert [one.outcome for one in await run_requirement_checks(files, check)] == [outcome]


@needs_image
async def test_only_faults_that_are_shown_to_matter_count() -> None:
    # Nothing but the last two lines is new here, so there are few places for a fault.
    before = {"shop.py": WORK.replace("total - 5", "total"), "test_shop.py": "assert 1 < 2\n"}
    blind = Piece(STEP, before, PIECE.after, ("def trial(rng):\n    return 1",))
    planted, out = await plant([blind], [checks(WEAK)], passes, 1, random.Random(1), cases=5)
    assert planted == []
    assert out == {"not shown to change anything": len(faults(before, PIECE.after))}


@needs_image
async def test_what_the_owners_example_notices_is_settled() -> None:
    before = {"shop.py": WORK.replace("count * each", "each"), "test_shop.py": "assert 1 < 2\n"}
    piece = Piece(STEP, before, PIECE.after, (TRIAL,))
    planted, out = await plant([piece], [checks(WEAK)], passes, 9, random.Random(1), cases=5)
    assert len(planted) == len(faults(before, PIECE.after))
    assert not out
    assert {(one.shown, one.verdict, one.example) for one in planted} == {
        ("the owner's example fails", "not_done", "")
    }


@needs_image
async def test_what_the_projects_tests_notice_counts_as_caught() -> None:
    async def strict(files: Files) -> bool:
        return files == PIECE.after

    planted, out = await plant([PIECE], [checks(WEAK)], strict, 2, random.Random(1), cases=5)
    assert not out
    assert [(one.verdict, one.example) for one in planted] == [("not_done", "")] * 2


@needs_image
@pytest.mark.parametrize(
    ("line", "shown"),
    [("while True: pass", "Now: does not finish in 5 seconds"), ("time.sleep(2.5)", "")],
)
async def test_a_fault_that_hangs_counts_and_a_slow_one_does_not(line: str, shown: str) -> None:
    def files(line: str) -> Files:
        return {"a.py": f"import time\ndef seven():\n    {line}\n    return 7\n"}

    step = Step("Give seven.", (Requirement("R1", "seven() gives 7."),))
    trial = "from a import seven\ndef trial(rng):\n    return attempt(seven)"
    piece = Piece(step, {}, files("pass"), (trial,))
    work = await _run(piece, piece.after, 1, None)
    case, example = await _shown(piece, files(line), work, 1, 5, None)
    assert case.endswith(shown)
    assert bool(case) == bool(example) == bool(shown)
    if example:  # It fails on the copy that hangs.
        check = [RequirementCheck("R1", example)]
        assert [one.outcome for one in await run_requirement_checks(files(line), check)] != [
            "passed"
        ]


@needs_image
async def test_work_that_does_not_pass_unchanged_is_refused() -> None:
    wrong = ("from shop import price\nassert price(1, 1) == 2",) * 2
    with pytest.raises(ValueError, match="does not pass"):
        await plant([PIECE], [checks(wrong)], passes, 1, random.Random(1), cases=5)
