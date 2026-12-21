from pathlib import Path

import pytest

from facilitator.core.labels import Record, ask_owner, labelled, load, save, settle
from facilitator.core.trust import Labelled, standing

OK = Labelled("done", True, "owner")
FALSE_ALARM = Labelled("not_done", True, "owner")
CAUGHT = Labelled("not_done", False, "owner")
MISSED = Labelled("done", False, "owner")
FLAGGED = Labelled("unproven", False, "owner")
SUITE = Labelled("not_done", False, "suite")
EARNED = [OK] * 20 + [CAUGHT] * 10 + [FLAGGED] * 9 + [MISSED]


@pytest.mark.parametrize(
    ("stops", "acting"),
    [
        ([], False),
        (EARNED, True),
        (EARNED[1:], False),  # 19 correct stops.
        (EARNED[:-1], False),  # 19 wrong stops.
        ([OK] * 19 + [FALSE_ALARM] + [CAUGHT] * 20, True),
        ([OK] * 18 + [FALSE_ALARM] * 2 + [CAUGHT] * 20, False),
        ([OK] * 20 + [CAUGHT] * 9 + [FLAGGED] * 11, False),  # "unproven" is not a catch.
        ([OK] * 20 + [CAUGHT] * 18 + [MISSED] * 2, False),
        ([OK] * 20 + [MISSED] * 2 + [CAUGHT] * 37, False),  # 2 in 39 is still too many.
        ([OK] * 20 + [MISSED] * 2 + [CAUGHT] * 38, True),
        ([OK] * 20 + [CAUGHT] * 38 + [MISSED] * 2, False),  # Both are among the latest 20.
        ([OK] * 20 + [SUITE] * 20, False),  # The project's tests caught these, not the verifier.
    ],
)
def test_when_the_verifier_may_act(stops: list[Labelled], acting: bool) -> None:
    assert standing(stops).acting == acting


def test_it_falls_back_on_more_than_three_false_alarms_in_thirty() -> None:
    assert standing(EARNED + [FALSE_ALARM] * 3).acting
    assert not standing(EARNED + [FALSE_ALARM] * 4).acting
    # Old false alarms leave the window.
    spread = ([FALSE_ALARM] * 3 + [OK] * 30) * 3
    assert standing(EARNED + spread).acting


def test_it_falls_back_on_more_than_one_miss_in_twenty() -> None:
    assert not standing([*EARNED, MISSED]).acting
    # The old miss leaves the window after 20 more wrong stops.
    assert standing(EARNED + [CAUGHT] * 20 + [MISSED]).acting
    assert not standing(EARNED + [CAUGHT] * 20 + [MISSED] * 2).acting


def test_after_falling_back_it_must_earn_it_again() -> None:
    fallen = EARNED + [FALSE_ALARM] * 4
    assert not standing(fallen + [OK] * 20).acting
    assert standing(fallen + EARNED).acting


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
