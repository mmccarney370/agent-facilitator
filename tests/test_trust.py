from pathlib import Path

import pytest

from facilitator.core.labels import Record, approved, ask_owner, labelled, load, save, settle
from facilitator.core.trust import Labelled, standing
from facilitator.verify.verdict import State

OK = Labelled("done", True, "owner")
FALSE_ALARM = Labelled("not_done", True, "owner")
CAUGHT = Labelled("not_done", False, "owner")
MISSED = Labelled("done", False, "owner")
FLAGGED = Labelled("unproven", False, "owner")
SUITE = Labelled("not_done", False, "suite")
PLANT = Labelled("not_done", False, "planted")
PLANT_MISSED = Labelled("done", False, "planted")
PLANT_FLAGGED = Labelled("unproven", False, "planted")
NOTICED = Labelled("not_done", False, "planted", noticed=True)
WAITING = Labelled("not_done", False, "planted", waiting=True)
PLANTS = [PLANT] * 74
REAL = [OK] * 20 + [CAUGHT] * 17
EARNED = REAL + PLANTS


def acting(stops: list[Labelled]) -> bool:
    return standing(stops, confirmed=True).acting


@pytest.mark.parametrize(
    ("stops", "may"),
    [
        ([], False),
        (EARNED, True),
        (EARNED[1:], False),  # 19 correct stops.
        ([OK] * 20 + [CAUGHT] * 16 + PLANTS, False),  # 16 real wrong stops.
        ([OK] * 20 + PLANTS * 5, False),  # Planted faults never stand in for real ones.
        ([OK] * 20 + [CAUGHT] * 200, False),  # And real ones do not stand in for them.
        (EARNED[:-1], False),  # 73 planted faults.
        ([*REAL, PLANT_MISSED, *[PLANT] * 121], False),
        ([*REAL, PLANT_MISSED, *[PLANT] * 122], True),  # One miss takes 123.
        (REAL + [PLANT] * 37 + [PLANT_FLAGGED] * 37, True),
        (REAL + [PLANT] * 36 + [PLANT_FLAGGED] * 38, False),  # "unproven" is not a catch.
        ([OK] * 20 + [CAUGHT] * 9 + [FLAGGED] * 8 + PLANTS, True),
        # Good tests cannot stand in for the verifier: 17 must get past them, and half be caught.
        ([*REAL, *[NOTICED] * 200], False),
        ([*REAL, *[PLANT] * 16, *[NOTICED] * 200], False),
        ([*REAL, *[PLANT] * 17, *[NOTICED] * 57], True),
        ([*REAL, *[PLANT] * 17, *[NOTICED] * 56], False),
        ([*REAL, *[PLANT] * 9, *[PLANT_FLAGGED] * 10, *[NOTICED] * 200], False),
        ([*REAL, PLANT_MISSED, *[PLANT] * 27, *[NOTICED] * 200], False),  # Of 28 past the tests.
        ([*REAL, PLANT_MISSED, *[PLANT] * 28, *[NOTICED] * 94], True),
        ([*REAL, *[WAITING] * 74], False),  # Caught, but the owner has not settled them.
        ([OK] * 20 + [CAUGHT] * 8 + [FLAGGED] * 9 + PLANTS, False),
        ([OK] * 20 + [MISSED] + [CAUGHT] * 27 + PLANTS, False),  # One miss takes 29.
        ([OK] * 20 + [MISSED] + [CAUGHT] * 28 + PLANTS, True),
        ([OK] * 20 + [MISSED] * 2 + [CAUGHT] * 38 + PLANTS, True),
        ([OK] * 19 + [FALSE_ALARM] + [CAUGHT] * 17 + PLANTS, True),
        ([OK] * 18 + [FALSE_ALARM] * 2 + [CAUGHT] * 17 + PLANTS, False),
        ([OK] * 20 + [SUITE] * 20 + PLANTS, False),  # The project's tests caught these.
    ],
)
def test_when_the_verifier_may_act(stops: list[Labelled], may: bool) -> None:
    assert acting(stops) == may


def test_a_setup_that_has_not_passed_the_sealed_set_never_acts() -> None:
    now = standing(EARNED * 3, confirmed=False)
    assert not now.acting
    assert "has not passed the sealed set" in str(now)


def test_real_and_planted_faults_are_reported_apart() -> None:
    now = standing([OK, CAUGHT, MISSED, PLANT, PLANT, PLANT_FLAGGED, SUITE], confirmed=True)
    assert "Real wrong stops: caught 1 of 2 and called 1 done" in str(now)
    assert "Planted faults: caught 2 of 3 and called 0 done" in str(now)


def test_both_numbers_for_planted_faults_and_what_waits_are_reported() -> None:
    now = standing([PLANT, PLANT_MISSED, NOTICED, NOTICED, WAITING], confirmed=True)
    assert "Planted faults: caught 3 of 5 and called 2 done" in str(now)
    assert "got past the tests: caught 1 of 3 and called 2 done" in str(now)
    assert "1 wait for the owner and count as called done" in str(now)


def test_it_falls_back_on_more_than_three_false_alarms_in_thirty() -> None:
    assert acting(EARNED + [FALSE_ALARM] * 3)
    assert not acting(EARNED + [FALSE_ALARM] * 4)
    # Old false alarms leave the window.
    assert acting(EARNED + ([FALSE_ALARM] * 3 + [OK] * 30) * 3)


@pytest.mark.parametrize(("hit", "miss"), [(CAUGHT, MISSED), (PLANT, PLANT_MISSED)])
def test_it_falls_back_on_more_than_one_miss_in_twenty(hit: Labelled, miss: Labelled) -> None:
    assert acting([*EARNED, miss])
    assert not acting([*EARNED, miss, miss])
    # The old miss leaves the window after 20 more wrong stops of its kind.
    assert acting([*EARNED, miss, *[hit] * 20, miss])


def test_a_real_miss_and_a_planted_one_are_not_added_up() -> None:
    assert acting([*EARNED, MISSED, PLANT_MISSED])


def test_after_falling_back_it_must_earn_it_again() -> None:
    fallen = EARNED + [FALSE_ALARM] * 4
    assert not acting(fallen + REAL)
    assert acting(fallen + EARNED)


def test_only_clear_cases_are_settled_without_the_owner() -> None:
    assert settle(old_tests_pass=False, held_back_pass=True) == (False, "suite")
    assert settle(old_tests_pass=True, held_back_pass=False) == (False, "held_back")
    assert settle(old_tests_pass=True, held_back_pass=True) == (True, "held_back")
    assert settle(old_tests_pass=True, held_back_pass=None) is None


def record(id: str, verifier: str = "v1") -> Record:
    return Record(
        id=id, verifier=verifier, goal="Sort names", requirements=["names are sorted"],
        files={"a.py": 3}, diff="a.diff", verdict="not_done", reasons=["R1: secret reason"],
    )  # fmt: skip


def test_every_requirement_is_judged_and_one_unmet_is_wrong(tmp_path: Path) -> None:
    path = tmp_path / "stops.jsonl"
    stop = record("1").model_copy(update={"requirements": ["sorted", "no repeats"]})
    save(path, [stop, stop.model_copy(update={"id": "2"})])
    answers = iter(["y", "n", "u", "y"])
    ask_owner(path, lambda question: next(answers), lambda text: None)
    assert [item.label for item in load(path)] == ["wrong", "unsure"]


def test_the_questions_do_not_depend_on_the_verdict(tmp_path: Path) -> None:
    def seen(verdict: str) -> list[str]:
        path = tmp_path / f"{verdict}.jsonl"
        save(path, [record("1").model_copy(update={"verdict": verdict})])
        asked: list[str] = []
        shown: list[str] = []

        def ask(question: str) -> str:
            asked.extend([*shown, question])
            return "y"

        ask_owner(path, ask, shown.append)
        return asked

    assert seen("done") == seen("not_done") == seen("unproven")


def test_the_owner_answers_before_the_verdict_is_shown(tmp_path: Path) -> None:
    path = tmp_path / "stops.jsonl"
    save(path, [record("1"), record("2"), record("3")])
    shown: list[str] = []
    answers = iter(["what?", "y", "u", "q"])

    def ask(question: str) -> str:
        so_far = "\n".join(shown).split("Stop ")[-1]
        assert "secret reason" not in so_far
        assert "not_done" not in so_far
        return next(answers)

    ask_owner(path, ask, shown.append)
    assert [item.label for item in load(path)] == ["right", "unsure", None]
    assert "secret reason" in "\n".join(shown)
    assert labelled(load(path), "v1") == [FALSE_ALARM]  # "unsure" does not count either way.
    assert labelled(load(path), "v2") == []


def change(id: str, verdict: State) -> Record:
    return Record(
        id=id, verifier="v1", goal="Sort names", requirements=["sorted", "no repeats"],
        requirement_ids=["R1", "R2"], files={"a.py": 1}, diff="a.py:3, limit", verdict=verdict,
        reasons=[], source="planted", shown="sort([]) gave [] and now gives None", example="code",
    )  # fmt: skip


def test_the_owner_settles_planted_changes_without_seeing_a_verdict(tmp_path: Path) -> None:
    def run(verdict: State, answers: list[str]) -> tuple[list[str], list[Record]]:
        path = tmp_path / "planted.jsonl"
        save(path, [change(str(number), verdict) for number in range(5)])
        shown: list[str] = []
        left = iter(answers)

        def ask(question: str) -> str:
            shown.append(question)
            return next(left)

        ask_owner(path, ask, shown.append)
        return shown[:-1], load(path)  # The last line is the score.

    answers = ["w", "7", "2", "e", "b", "u", "q"]
    seen, records = run("done", answers)
    assert seen == run("not_done", answers)[0]
    assert "5 planted changes wait for you" in seen[0]
    assert [one.label for one in records] == ["wrong", "either", "wrong", None, None]
    # Only where the old result is right does the case become an example.
    assert [(one.requirement, one.code) for one in approved(records)] == [("R2", "code")]
    # "Either is fine" is gone whatever the verdict was, and what is open counts as called done.
    both: list[tuple[State, int]] = [("done", 4), ("not_done", 2)]
    for verdict, missed in both:
        now = standing(labelled(run(verdict, answers)[1], "v1"), confirmed=True)
        assert (now.planted.judged, now.planted.missed, now.waiting) == (4, missed, 2)
