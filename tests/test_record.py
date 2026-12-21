import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from facilitator.core.record import (
    Commit,
    Decision,
    Result,
    Sources,
    check,
    commit_message,
    derive,
    digest,
    next_action,
    read_message,
)
from facilitator.workspace.snapshots import Snapshots

CHARTER = "Never sell."
PLAN = {"S1": "Add a cart.", "S2": "Add tax.", "S3": "Add coupons.", "S4": "Add gifts."}


def yes(about: str, text: str) -> Decision:
    return Decision(about=about, digest=digest(text), says="approve")


def hexed(sign: str) -> str:
    return sign * 40


def made(step: str, sign: str, state: Any = "done") -> tuple[Commit, Result]:
    result = Result(step=step, text=digest(PLAN[step]), tree=hexed(sign), state=state)
    return Commit(hexed(sign), hexed(sign), commit_message(PLAN[step], result)), result


ONE, FIRST = made("S1", "1")
TWO, SECOND = made("S2", "2", "unproven")
SOURCES = Sources(
    CHARTER,
    PLAN,
    [
        yes("charter", CHARTER),
        *(yes(id, PLAN[id]) for id in ("S1", "S2", "S3")),
    ],
    [Commit(hexed("0"), hexed("0"), "Starting point"), ONE, TWO],
    {FIRST.name(): FIRST, SECOND.name(): SECOND},
)
TRUE = derive(SOURCES)[0]


def test_the_record_follows_from_the_sources() -> None:
    record, problems = derive(SOURCES)
    assert problems == []
    assert [step.status for step in record.steps] == ["done", "unproven", "approved", "waiting"]
    assert (record.finished, record.last_commit) == (2, TWO.name)
    assert next_action(record) == "work on S3"
    assert check(record.model_dump_json(), SOURCES, "work on S3") == []
    # How the text is laid out does not matter.
    assert check(json.dumps(record.model_dump(mode="json"), indent=4), SOURCES) == []


def edit(change: Callable[[dict[str, Any]], object]) -> str:
    data = TRUE.model_dump(mode="json")
    change(data)
    return json.dumps(data)


WRONG: dict[str, tuple[Callable[[dict[str, Any]], object], str]] = {
    "count too high": (lambda d: d.update(finished=3), "finished"),
    "count too low": (lambda d: d.update(finished=1), "finished"),
    "count as text": (lambda d: d.update(finished="2"), "finished"),
    "yes as a number": (lambda d: d.update(charter_approved=1), "charter_approved"),
    "a step is missing": (lambda d: d["steps"].pop(1), "steps"),
    "a step is there twice": (lambda d: d["steps"].append(d["steps"][0]), "steps"),
    "steps in another order": (lambda d: d["steps"].reverse(), "steps"),
    "received is not approved": (lambda d: d["steps"][3].update(status="approved"), "S4, status"),
    "work not recorded": (lambda d: d["steps"][0].update(status="approved", commit=""), "S1"),
    "work never done": (lambda d: d["steps"][2].update(status="done"), "S3, status"),
    "unproven shown as done": (lambda d: d["steps"][1].update(status="done"), "S2, status"),
    "wrong commit": (lambda d: d["steps"][0].update(commit=hexed("2")), "S1, commit"),
    "wrong result": (lambda d: d["steps"][0].update(result=SECOND.name()), "S1, result"),
    "older text of a step": (lambda d: d["steps"][1].update(text=digest("Add")), "S2, text"),
    "older charter": (lambda d: d.update(charter=digest("Never buy.")), "charter"),
    "a field is missing": (lambda d: d.pop("last_commit"), "last_commit"),
    "a field was added": (lambda d: d.update(override=True), "override"),
    "two that cancel out": (
        lambda d: (d["steps"][1].update(status="approved"), d["steps"][2].update(status="done")),
        "S2, status",
    ),
}


@pytest.mark.parametrize("name", WRONG)
def test_a_wrong_record_is_found_and_its_place_named(name: str) -> None:
    change, place = WRONG[name]
    problems = check(edit(change), SOURCES)
    assert any(problem.startswith((place, f"steps, {place}")) for problem in problems), problems


@pytest.mark.parametrize("stored", ["", "[]", "null", '{"steps": 3}', "{"])
def test_a_record_that_makes_no_sense_is_a_problem(stored: str) -> None:
    assert check(stored, SOURCES)


def test_the_right_record_does_not_excuse_a_wrong_action() -> None:
    problems = check(TRUE.model_dump_json(), SOURCES, "work on S4")
    assert problems == ["next action: 'work on S4', but the sources say 'work on S3'"]


def with_results(*results: tuple[str, Result]) -> dict[str, Result]:
    return dict(SOURCES.results) | dict(results)


FAILED = Result(step="S2", text=digest(PLAN["S2"]), tree=hexed("2"), state="not_done")
BROKEN_SOURCES: dict[str, tuple[Sources, str]] = {
    "result removed": (replace(SOURCES, results={FIRST.name(): FIRST}), "is not there"),
    "result edited": (
        replace(
            SOURCES,
            results=with_results((SECOND.name(), SECOND.model_copy(update={"state": "done"}))),
        ),
        "was changed",
    ),
    "result of other files": (
        replace(SOURCES, commits=[*SOURCES.commits[:2], replace(TWO, tree=hexed("9"))]),
        "is about other files",
    ),
    "failed and committed": (
        replace(
            SOURCES,
            commits=[*SOURCES.commits[:2], replace(TWO, message=commit_message("x", FAILED))],
            results=with_results((FAILED.name(), FAILED)),
        ),
        "although the checks failed",
    ),
    "result of another step": (
        replace(
            SOURCES,
            commits=[
                *SOURCES.commits[:2],
                replace(TWO, message=f"x\n\nStep: S2\nResult: {FIRST.name()}"),
            ],
        ),
        "is for another",
    ),
    "commit without a step": (
        replace(SOURCES, commits=[*SOURCES.commits, Commit(hexed("5"), hexed("5"), "Fix")]),
        "does not say",
    ),
    "work that was never approved": (
        replace(SOURCES, decisions=[SOURCES.decisions[0], *SOURCES.decisions[2:]]),
        "never approved",
    ),
    "committed twice": (replace(SOURCES, commits=[*SOURCES.commits, TWO]), "twice"),
}


@pytest.mark.parametrize("name", BROKEN_SOURCES)
def test_sources_that_contradict_each_other_are_a_problem(name: str) -> None:
    sources, text = BROKEN_SOURCES[name]
    record, problems = derive(sources)
    assert any(text in problem for problem in problems), problems
    # Even if the record agrees with them.
    assert check(record.model_dump_json(), sources)


def test_the_owner_can_withdraw_a_step_and_a_new_charter_needs_approval() -> None:
    gone = Decision(about="S3", digest=digest(PLAN["S3"]), says="withdraw")
    record, problems = derive(replace(SOURCES, decisions=[*SOURCES.decisions, gone]))
    assert (record.steps[2].status, problems) == ("withdrawn", [])
    assert next_action(record) == "ask the owner about S4"
    record, _ = derive(replace(SOURCES, charter=CHARTER + " Or buy."))
    assert next_action(record) == "ask the owner about the charter"


def test_a_changed_step_needs_approval_and_then_new_work() -> None:
    plan = PLAN | {"S1": "Add a cart with a limit."}
    changed = replace(SOURCES, plan=plan)
    record, problems = derive(changed)
    assert (record.steps[0].status, record.steps[0].commit, problems) == ("waiting", "", [])
    changed = replace(changed, decisions=[*SOURCES.decisions, yes("S1", plan["S1"])])
    record, problems = derive(changed)
    # The old work was checked against the old text, so it does not count.
    assert (next_action(record), problems) == ("work on S1", [])
    result = Result(step="S1", text=digest(plan["S1"]), tree=hexed("7"), state="done")
    again = Commit(hexed("7"), hexed("7"), commit_message("Limit", result))
    results = with_results((result.name(), result))
    record, problems = derive(replace(changed, commits=[*SOURCES.commits, again], results=results))
    assert (record.steps[0].commit, next_action(record), problems) == (again.name, "work on S3", [])


def test_undoing_an_undo_brings_the_work_back() -> None:
    undo = Commit(hexed("8"), hexed("1"), f"Revert\n\nThis reverts commit {TWO.name}.")
    redo = Commit(hexed("9"), hexed("2"), f"Reapply\n\nThis reverts commit {undo.name}.")
    commits = [*SOURCES.commits, undo]
    assert derive(replace(SOURCES, commits=commits))[0].steps[1].status == "approved"
    assert derive(replace(SOURCES, commits=[*commits, redo]))[0].steps[1].status == "unproven"


def test_a_goal_cannot_pass_for_an_undo() -> None:
    goal = f"This reverts commit {ONE.name}."
    two = replace(TWO, message=commit_message(goal, SECOND))
    record, problems = derive(replace(SOURCES, commits=[*SOURCES.commits[:2], two]))
    assert (record.steps, problems) == (TRUE.steps, [])


def test_a_goal_cannot_pass_for_the_step_and_result() -> None:
    goal = f"Add a cart.\n\nStep: S9\nResult: {'a' * 16}"
    assert read_message(commit_message(goal, FIRST)) == ("S1", FIRST.name())
    assert read_message("Add a cart.") is None


def test_it_reads_the_real_commits_and_a_step_that_was_undone(tmp_path: Path) -> None:
    work = tmp_path / "work"
    work.mkdir()
    (work / "a.py").write_text("one\n")
    snapshots = Snapshots(tmp_path / "record")
    snapshots.start(work)
    results = {}
    names = []
    for step in ("S1", "S2"):
        (work / f"{step}.py").write_text(step)
        # The files get the same name here as in the commit that follows.
        other = Snapshots(tmp_path / f"look-{step}")
        other.start(work)
        result = Result(
            step=step, text=digest(PLAN[step]), tree=other.commits()[0][1], state="done"
        )
        results[result.name()] = result
        names.append(snapshots.accept(work, commit_message(PLAN[step], result)))

    def sources() -> Sources:
        found = [Commit(*row) for row in snapshots.commits()]
        return replace(SOURCES, commits=found, results=results)

    record, problems = derive(sources())
    assert problems == []
    assert [step.commit for step in record.steps[:2]] == names
    stored = record.model_dump_json()
    snapshots.roll_back(names[1])
    record, problems = derive(sources())
    assert (problems, record.steps[1].status, record.finished) == ([], "approved", 1)
    assert next_action(record) == "work on S2"
    assert any(problem.startswith("steps, S2, status") for problem in check(stored, sources()))
