"""The steps from a signed charter. Every reply is scripted."""

import asyncio
from pathlib import Path
from typing import Any

import pytest
from test_planner_charter import CODED, KEEP, SEVEN, SHARED, drafted, line, run
from test_planner_questions import Model, flat, found, raw

from facilitator.planner import charter, steps
from facilitator.planner.charter import Charter, NotSigned

TEXTS = [f"It does {word}." for word in ("one", "two", "three", "four", "five", "six", "seven")]


def signed(*texts: str, **more: Any) -> Charter:
    rows = [line(one, (1, "my books")) for one in texts]
    return charter.sign(drafted({"charter": {"lines": rows}} | more))


def step(*lines: int, title: str = "", **more: Any) -> dict[str, Any]:
    return {
        "title": title or f"Lines {lines}", "does": "It is built.", "lines": list(lines),
        "tests": [], "do": "You type 1.", "see": "It shows 1.", "needs": [],
    } | more  # fmt: skip


def cut(made: Charter, *rows: Any, **more: Any) -> tuple[steps.Steps, Model]:
    model = Model({"steps": {"steps": list(rows)}} | more)
    return asyncio.run(steps.cut(made, model)), model


def test_good_steps_have_every_line_once_and_are_signed_one_by_one() -> None:
    made = signed(*TEXTS)
    plan, model = cut(made, step(1, 2, 3), step(4, 5), step(6, 7))
    assert not plan.faults and model.asked == ["steps", "amounts"]
    assert "7. It does seven. Test: Try it." in model.prompts["steps"]
    assert steps.unsigned(plan, made) == [1, 2, 3]
    plan = steps.sign(plan, 2, made)
    assert steps.unsigned(plan, made) == [1, 3]
    assert steps.page(plan, made).count("Not signed.") == 2


@pytest.mark.parametrize(
    ("rows", "fault"),
    [
        ([step(1, 2)], "No step has line 3: It does three."),
        ([step(1, 2), step(2, 3)], "Line 2 is in 2 steps."),
        ([step(1, 2, 3, 9)], "There is no line 9."),
        ([step(1, 2, 3), step()], "Step 2 has no line"),
        ([step(1, 2, 3, see="")], "Step 1 does not say how you try it"),
        ([step(1, 2, 3, does=" ")], "Step 1 does not say what is built."),
        ([step(1, 2, title="Same"), step(3, title="Same")], "Step 1 has the same title"),
        (["no step"], "Step 1 has no line"),
        ([], "There is no step."),
    ],
)
def test_faulty_steps_go_back_to_the_model_and_cannot_be_signed(rows: Any, fault: str) -> None:
    made = signed(*TEXTS[:3])
    plan, model = cut(made, *rows)
    assert model.asked == ["steps"] * steps.TRIES
    assert any(one.startswith(fault) for one in plan.faults)
    assert fault in flat(steps.page(plan, made)) and "CAN'T BE SIGNED" in steps.page(plan, made)
    if rows:
        assert f"- {fault}" in model.prompts["steps"]  # It is told what was wrong.
    with pytest.raises(ValueError, match="can't be signed"):
        steps.sign(plan, 1, made)


def test_a_step_that_is_too_large_is_refused() -> None:
    made = signed(*TEXTS[: steps.LARGEST + 1])
    plan, _ = cut(made, step(*range(1, steps.LARGEST + 2)))
    assert plan.faults == (f"Step 1 is too large: {steps.LARGEST + 1} lines, and 5 at most.",)


def test_a_line_that_cannot_be_tested_is_in_no_signed_step() -> None:
    rows = [line(TEXTS[0], (1, "my books"), example="")]
    made = charter.sign(drafted({"charter": {"lines": rows}}))
    plan, model = cut(made, step(1))
    assert "Line 1 can't be tested" in plan.faults[0]
    assert "It does one. No test yet." in model.prompts["steps"]
    plan, _ = cut(made, step(1, tests=[{"line": 1, "test": "Type 1, and it shows one."}]))
    assert not plan.faults
    assert "The test: Type 1, and it shows one." in steps.page(plan, made)


def test_what_always_holds_comes_after_something_it_follows_from_and_is_tried_again() -> None:
    rule = {"text": "Nothing gets lost.", "test": "Add, then remove.", "lines": [2]}
    made = signed(*TEXTS[:3], always={"rules": [rule]})
    plan, _ = cut(made, step(1, 4), step(2), step(3))
    assert plan.faults == ("Line 4 comes before anything that it follows from.",)
    plan, model = cut(made, step(1), step(2, 4), step(3))
    assert not plan.faults
    assert "Nothing gets lost. Test: Add, then remove. It follows from line 2." in flat(
        model.prompts["steps"]
    )
    assert "Tried again after this step: line 4." in steps.page(plan, made)


@pytest.mark.parametrize(("needs", "blocked"), [([1], 1), ([], 2), ([7], 2)])
def test_an_open_question_comes_before_a_step_even_if_the_model_forgets_it(
    needs: list[int], blocked: int
) -> None:
    rows = {"lines": [line(one, (1, "my books")) for one in TEXTS[:2]]}
    made = charter.sign(drafted({"vague": found(raw("First?")), "charter": rows}, "later"))
    plan, model = cut(made, step(1, needs=needs), step(2))
    assert "Question 1: First?" in model.prompts["steps"]
    assert "FIRST WE NEED YOUR ANSWER to question 1: First?" in steps.page(plan, made)
    with pytest.raises(ValueError, match="needs your answer to question 1 first"):
        steps.sign(plan, blocked, made)
    assert steps.sign(plan, 3 - blocked, made).signed


def test_no_steps_without_a_signature_or_for_what_cannot_be_built(tmp_path: Path) -> None:
    made = signed(*TEXTS[:2])
    for bad in (made.model_copy(update={"signature": ""}), made.model_copy(update={"unused": ()})):
        with pytest.raises(NotSigned):
            cut(bad, step(1, 2))
    with pytest.raises(ValueError, match="can't build line 1 yet"):
        cut(signed("It runs on a phone."), step(1))


def test_only_steps_that_were_all_signed_can_be_read_back(tmp_path: Path) -> None:
    made, path = signed(*TEXTS[:2]), tmp_path / "steps.json"
    plan, _ = cut(made, step(1), step(2))
    half = steps.sign(plan, 1, made)
    whole = steps.sign(half, 2, made)
    steps.save(path, whole, made)
    assert steps.load_signed(path, made) == whole
    first = whole.steps[0].model_copy(update={"does": "It is built in another way."})
    changed = whole.model_copy(update={"steps": (first, whole.steps[1])})
    for bad in (plan, half, changed):
        steps.save(path, bad, made)
        with pytest.raises(NotSigned):
            steps.load_signed(path, made)
    steps.save(path, whole, made)
    other = signed(*TEXTS[:2], added={"lines": [{"number": 1, "words": "one"}]})
    with pytest.raises(NotSigned):  # The same steps, but signed for another charter.
        steps.load_signed(path, other)


def test_the_model_may_fail_and_then_there_is_nothing_to_sign() -> None:
    made = signed(*TEXTS[:2])
    model = Model({"steps": None})
    plan = asyncio.run(steps.cut(made, model))
    assert plan.faults == ("The model gave no usable reply.",) and not plan.steps


# --- The command, with a made-up owner. ---

STAYS = "a"  # Whoever goes home early shares no new costs.


def test_each_step_needs_its_own_signature_and_enter_is_none(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    typed = ("sign", "", "yes", "sign", "sign 1", "", "y", "sign 3", "sign 9", "stop")
    path = run("shared-costs", tmp_path, *SHARED, *KEEP, *typed[3:])
    said = capsys.readouterr().out
    assert "Signed: step 1. Not signed yet: 2, 3, 4, 5, 6, 7." in said
    assert "step 3 can't be signed: it needs your answer to question 6 first" in said
    assert "there is no step 9" in said
    assert not path.with_name("scripted-shared-costs-steps.json").exists()


def test_an_answer_to_what_was_left_open_changes_the_charter_and_keeps_equal_steps(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    typed = (*SHARED, *KEEP, "sign", "answer 2", "sign 1", "sign 2", "answer 6", STAYS, "sign")
    path = run("shared-costs", tmp_path, *typed, *SEVEN[2:], *CODED)
    said = capsys.readouterr().out
    assert "Question 2 is not open." in said
    assert "Signed: step 7. Not signed yet: none." in said
    made = charter.load_signed(path)
    assert any("goes home early, they share no costs" in one.text for one in made.lines)
    plan = steps.load_signed(path.with_name("scripted-shared-costs-steps.json"), made)
    assert len(plan.steps) == 7 and not any(one.needs for one in plan.steps)


def test_the_owner_can_object_to_a_step_or_go_back(tmp_path: Path) -> None:
    typed = ("sign", "wrong 9", "wrong 2", "", "wrong 2", "Smaller.", "back", "add", "It is red.")
    path = run("shared-costs", tmp_path, *SHARED, *KEEP, *typed, "", "sign", "sign 1", "stop")
    assert any(one.text == "It is red." for one in charter.load_signed(path).lines)
    made = signed(*TEXTS[:1])
    model = Model({"steps": {"steps": [step(1)]}})
    asyncio.run(steps.cut(made, model, remarks=['about "One": Smaller.']))
    assert 'The person said about earlier steps: about "One": Smaller.' in model.prompts["steps"]


def test_nothing_is_cut_from_an_idea_that_cannot_be_built(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run("contradicts-itself", tmp_path, "a", "c", "a", "b", "a", "sign")
    assert "so there are no steps" in capsys.readouterr().out
