import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from facilitator.core.message import Lines, write
from facilitator.core.record import (
    CHECK_ALL,
    MAX_TRIES,
    Commit,
    Decision,
    FullPass,
    Recheck,
    Result,
    Sources,
    Tried,
    check,
    derive,
    next_action,
    read_commits,
)
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.stop import OlderTests, Second
from facilitator.verify.verdict import Ending, Ran
from facilitator.workspace.snapshots import Snapshots

CHARTER = "Never sell."
CODE = "assert True"  # Every requirement here has the same example.


def step(id: str, goal: str) -> Step:
    return Step(goal, (Requirement("R1", goal, example=CODE),), id=id)


PLAN = {
    "S1": step("S1", "Add a cart."),
    "S2": step("S2", "Add tax."),
    "S3": step("S3", "Add coupons."),
    "S4": step("S4", "Add gifts."),
}


def ran(state: str = "done") -> tuple[Ran, ...]:
    """The owner's example and one group of a model's checks, for a state."""
    ends: dict[str, tuple[Ending, Ending]] = {
        "done": ("passed", "passed"),
        "unproven": ("passed", "failed"),
        "not_done": ("failed", "passed"),
    }
    owner, model = ends[state]
    return (
        Ran(requirement="R1", check=digest(CODE), source="owner", before="failed", after=owner),
        Ran(requirement="R1", check="b" * 16, source="model", before="failed", after=model),
        Ran(
            requirement="R1",
            check="c" * 16,
            source="model",
            group=1,
            before="failed",
            after="passed",
        ),
    )


AGREES = Second(state="agrees", solutions=("d" * 16, "e" * 16), trials=("f" * 16,), cases=300)
OPINION: dict[str, Any] = {
    "second": AGREES,
    "older": OlderTests(state="passed", files="a" * 16, names=("t",)),
}


def named(text: str | Step) -> str:
    return digest(text.text() if isinstance(text, Step) else text)


def yes(about: str, text: str | Step) -> Decision:
    return Decision(about=about, digest=named(text), says="approve")


def hexed(sign: str) -> str:
    return sign * 40


def work(step: str, sign: str, state: Any = "done", **more: Any) -> Result:
    base: dict[str, Any] = {"text": named(PLAN[step]), "charter": digest(CHARTER)}
    base |= {"rules_kept": True, "ran": ran(state) if state else ()}
    if state and more.get("kind", "work") == "work":
        base |= OPINION
    return Result(step=step, tree=hexed(sign), **(base | more))


def commit_message(goal: str, result: Result) -> str:
    return write(goal, Lines(result.step, result.name(), "c" * 64))


def made(step: str, sign: str, state: Any = "done") -> tuple[Commit, Result]:
    result = work(step, sign, state)
    return Commit(hexed(sign), hexed(sign), commit_message(PLAN[step].goal, result)), result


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


FAILED = work("S2", "2", "not_done")
BROKEN_SOURCES: dict[str, tuple[Sources, str]] = {
    "result removed": (replace(SOURCES, results={FIRST.name(): FIRST}), "is not there"),
    "result edited": (
        replace(
            SOURCES,
            results=with_results((SECOND.name(), SECOND.model_copy(update={"ran": ran()}))),
        ),
        "was changed",
    ),
    "result of other files": (
        replace(SOURCES, commits=[*SOURCES.commits[:2], replace(TWO, tree=hexed("9"))]),
        "about other files",
    ),
    "failed and committed": (
        replace(
            SOURCES,
            commits=[*SOURCES.commits[:2], replace(TWO, message=commit_message("x", FAILED))],
            results=with_results((FAILED.name(), FAILED)),
        ),
        "although the checks or the older tests failed",
    ),
    "result of another step": (
        replace(
            SOURCES,
            commits=[
                *SOURCES.commits[:2],
                replace(TWO, message=write("x", Lines("S2", FIRST.name()))),
            ],
        ),
        "is for another step",
    ),
    "commit without a step": (
        replace(SOURCES, commits=[*SOURCES.commits, Commit(hexed("5"), hexed("5"), "Fix")]),
        "does not say",
    ),
    "work that was never approved": (
        replace(SOURCES, decisions=[SOURCES.decisions[0], *SOURCES.decisions[2:]]),
        "never approved",
    ),
    "committed twice": (
        replace(SOURCES, commits=[*SOURCES.commits, TWO]),
        "twice without a failed check",
    ),
}


@pytest.mark.parametrize("name", BROKEN_SOURCES)
def test_sources_that_contradict_each_other_are_a_problem(name: str) -> None:
    sources, text = BROKEN_SOURCES[name]
    record, problems = derive(sources)
    assert any(text in problem for problem in problems), problems
    # Even if the record agrees with them.
    assert check(record.model_dump_json(), sources)


def test_the_owner_can_withdraw_a_step_and_a_new_charter_needs_approval() -> None:
    gone = Decision(about="S3", digest=named(PLAN["S3"]), says="withdraw")
    record, problems = derive(replace(SOURCES, decisions=[*SOURCES.decisions, gone]))
    assert (record.steps[2].status, problems) == ("withdrawn", [])
    assert next_action(record) == "ask the owner about S4"
    record, _ = derive(replace(SOURCES, charter=CHARTER + " Or buy."))
    assert next_action(record) == "ask the owner about the charter"


# From here on: the record matches its sources, and the project is not finished.

SMALL = Sources(
    CHARTER,
    {"S1": PLAN["S1"], "S2": PLAN["S2"]},
    SOURCES.decisions[:3],
    SOURCES.commits,
    SOURCES.results,
)


def full(
    at: Commit = TWO, *, rules: bool = True, charter: str = CHARTER,
    after: dict[str, FullPass] | None = None, **states: Any,
) -> dict[str, FullPass]:  # fmt: skip
    states = {"S1": "done", "S2": "done"} | states
    steps = [
        Recheck(step=id, text=named(PLAN[id]), ran=ran(state), **OPINION)
        for id, state in states.items()
        if state
    ]
    one = FullPass(
        start=hexed("0"),
        commit=at.name,
        tree=at.tree,
        charter=digest(charter),
        rules_kept=rules,
        tests="passed",
        steps=tuple(steps),
        after=next(iter(after or {}), ""),
    )
    return {one.name(): one}


def comes_next(sources: Sources) -> str:
    record, problems = derive(sources)
    assert problems == []
    assert check(record.model_dump_json(), sources, next_action(record)) == []
    return next_action(record)


def again(*ids: str, state: str = "done") -> tuple[Recheck, ...]:
    return tuple(Recheck(step=id, text=named(PLAN[id]), ran=ran(state), **OPINION) for id in ids)


def says(what: Any, about: str, subject: str | Step) -> Decision:
    return Decision(about=about, digest=named(subject), says=what)


DONE_TWO, DONE_SECOND = made("S2", "2")
SMALL = replace(
    SMALL,
    commits=[*SMALL.commits[:2], DONE_TWO],
    results={FIRST.name(): FIRST, DONE_SECOND.name(): DONE_SECOND},
)


def test_finished_needs_one_full_pass_on_the_last_commit() -> None:
    everything = "check everything on the last commit"
    assert comes_next(SMALL) == everything
    assert comes_next(replace(SMALL, passes=full(DONE_TWO))) == "finished"
    # Not one on an earlier commit, nor one that left a step out.
    assert comes_next(replace(SMALL, passes=full(ONE))) == everything
    assert comes_next(replace(SMALL, passes=full(DONE_TWO, S1=None))) == everything


def test_later_work_can_break_an_earlier_step() -> None:
    broken = full(DONE_TWO, S1="not_done")
    assert comes_next(replace(SMALL, passes=broken)) == "fix S1"
    # A second pass on the same files cannot wipe that out.
    assert comes_next(replace(SMALL, passes=broken | full(DONE_TWO, after=broken))) == "fix S1"
    rules = full(DONE_TWO, rules=False)
    assert comes_next(replace(SMALL, passes=rules)) == "fix what breaks the charter"
    result = work("S1", "3")
    fix = Commit(hexed("3"), hexed("3"), commit_message("Mend", result))
    mended = replace(
        SMALL, commits=[*SMALL.commits, fix], results=dict(SMALL.results) | {result.name(): result}
    )
    assert comes_next(replace(mended, passes=broken)) == "check everything on the last commit"
    assert comes_next(replace(mended, passes=broken | full(fix))) == "finished"


def test_a_changed_charter_makes_finished_steps_outdated() -> None:
    new = CHARTER + " Or buy."
    changed = replace(SMALL, charter=new, passes=full(DONE_TWO))
    assert comes_next(changed) == "ask the owner about the charter"
    changed = replace(changed, decisions=[*SMALL.decisions, yes("charter", new)])
    assert derive(changed)[0].steps[0].status == "outdated"
    assert comes_next(changed) == "check everything on the last commit"
    old = full(DONE_TWO)
    again = full(DONE_TWO, charter=new, after=old)
    assert comes_next(replace(changed, passes=old | again)) == "finished"
    failed = full(DONE_TWO, charter=new, S2="not_done", after=old)
    assert comes_next(replace(changed, passes=old | failed)) == "fix S2"


@pytest.mark.parametrize("reworded", [False, True])
def test_the_code_of_a_withdrawn_step_does_not_stay_unnoticed(reworded: bool) -> None:
    plan = dict(SMALL.plan) | ({"S2": step("S2", "Add tax later.")} if reworded else {})
    base = replace(SMALL, plan=plan, passes=full(DONE_TWO))
    withdrawn = [*SMALL.decisions, says("withdraw", "S2", plan["S2"])]
    ask = "ask the owner whether to keep the code of S2"
    assert comes_next(replace(base, decisions=withdrawn)) == ask
    keep = says("keep", "S2", DONE_TWO.name)
    assert comes_next(replace(base, decisions=[*withdrawn, keep])) == "finished"
    # An answer about other code, or from before the step was withdrawn, does not count.
    other = says("keep", "S2", ONE.name)
    assert comes_next(replace(base, decisions=[*withdrawn, other])) == ask
    assert comes_next(replace(base, decisions=[*SMALL.decisions, keep, withdrawn[-1]])) == ask
    remove = [*withdrawn, says("remove", "S2", DONE_TWO.name)]
    assert comes_next(replace(base, decisions=remove)) == "remove the code of S2"
    result = work("S2", "4", kind="removal", ran=(), others=again("S1"))
    gone = Commit(hexed("4"), hexed("4"), commit_message("Remove tax", result))
    base = replace(
        base,
        commits=[*SMALL.commits, gone],
        results=dict(SMALL.results) | {result.name(): result},
    )
    done = replace(base, decisions=remove, passes=full(gone, S2=None))
    assert comes_next(done) == "finished"
    assert "did not decide" in derive(replace(base, decisions=withdrawn))[1][0]


def test_a_step_that_was_withdrawn_and_then_rewritten_is_asked_about_again() -> None:
    gone = says("withdraw", "S3", PLAN["S3"])
    plan = {"S1": PLAN["S1"], "S3": PLAN["S3"]}
    decisions = [*SOURCES.decisions[:2], gone]
    results = {FIRST.name(): FIRST}
    base = Sources(CHARTER, plan, decisions, SOURCES.commits[:2], results, full(ONE, S2=None))
    assert comes_next(base) == "finished"
    rewritten = replace(base, plan=plan | {"S3": step("S3", "Add coupons by mail.")})
    assert comes_next(rewritten) == "ask the owner about S3"


def test_an_unproven_step_needs_the_owner_for_exactly_this_pass() -> None:
    def accept(passes: dict[str, FullPass], id: str = "S2") -> Decision:
        return Decision(about=id, digest=next(iter(passes)), says="accept")

    seen = full(DONE_TWO, S2="unproven")
    unproven = replace(SMALL, passes=seen)
    ask = "ask the owner whether to accept S2 unproven"
    assert comes_next(unproven) == ask
    for passes, then in ((seen, "finished"), (full(ONE, S2="unproven"), ask)):
        accepted = replace(unproven, decisions=[*SMALL.decisions, accept(passes)])
        assert comes_next(accepted) == then
    # What the owner accepted under one charter says nothing about the next, on the same files.
    new = CHARTER + " Or buy."
    decisions = [*SMALL.decisions, accept(seen), yes("charter", new)]
    again = full(DONE_TWO, S2="unproven", charter=new, after=seen)
    changed = replace(unproven, charter=new, decisions=decisions, passes=seen | again)
    assert comes_next(changed) == ask


def test_another_try_needs_the_owners_answer_a_change_and_proof() -> None:
    seen = full(TWO, S2="unproven")
    asked = Decision(about="S2", digest=next(iter(seen)), says="retry")
    base = replace(
        SMALL, commits=SOURCES.commits, results=SOURCES.results, passes=seen,
        decisions=[*SMALL.decisions, asked],
    )  # fmt: skip
    assert comes_next(base) == "try again on S2"
    used = Tried(step="S2", digest=asked.digest, answer=1)
    ask = "ask the owner whether to accept S2 unproven"
    assert comes_next(replace(base, tries=[used])) == "try again on S2"
    assert comes_next(replace(base, tries=[used] * MAX_TRIES)) == ask
    # Tries of another step or another answer do not count.
    other = [used.model_copy(update={"step": "S1"}), used.model_copy(update={"answer": 2})]
    assert comes_next(replace(base, tries=other * MAX_TRIES)) == "try again on S2"

    def second(sign: str, state: str = "done", tree: str = "") -> Sources:
        result = work("S2", tree or sign, state)
        commit = Commit(hexed(sign), hexed(tree or sign), commit_message("Again", result))
        results = {**base.results, result.name(): result}
        return replace(base, commits=[*base.commits, commit], results=results)

    assert comes_next(second("7")) == CHECK_ALL
    for sources, text in (
        (second("7", "unproven"), "without being proven"),
        (second("7", tree="2"), "without a change"),
        (replace(second("7"), decisions=SMALL.decisions), "twice without a failed check"),
        (replace(second("7"), passes={}), "twice without a failed check"),
    ):
        assert any(text in problem for problem in derive(sources)[1]), text


def test_a_full_pass_that_does_not_hold_up_is_a_problem() -> None:
    one = next(iter(full(DONE_TWO).values()))
    for wrong, text in (
        ({"x": one}, "was changed"),
        (full(replace(DONE_TWO, tree=hexed("9"))), "never committed"),
        (full(DONE_TWO, charter="Another."), "never approved"),
    ):
        problems = derive(replace(SMALL, passes=wrong))[1]
        assert any(text in problem for problem in problems), problems


def undoing(
    target: Commit, sign: str, tree: str, others: tuple[str, ...] = ("S1",)
) -> tuple[Commit, Result]:
    result = work("S2", tree, kind="undo", undoes=target.name, ran=(), others=again(*others))
    return Commit(hexed(sign), hexed(tree), commit_message("Undo", result), hexed(tree)), result


def test_an_undo_is_not_trusted_by_its_message() -> None:
    undo, result = undoing(DONE_TWO, "8", "1")
    results = dict(SMALL.results) | {result.name(): result}
    base = replace(SMALL, commits=[*SMALL.commits, undo], results=results)
    assert comes_next(base) == "work on S2"
    for wrong, text in (
        (replace(undo, undo_tree=hexed("5")), "holds other files"),
        (replace(undo, undo_tree=""), "cannot work out"),
        # What git writes by itself says nothing about any check.
        (replace(undo, message=f"This reverts commit {DONE_TWO.name}."), "does not say"),
    ):
        record, problems = derive(replace(base, commits=[*SMALL.commits, wrong]))
        assert text in problems[0]
        assert record.steps[1].status == "done"  # The undo does not count.


def test_a_changed_step_needs_approval_and_then_new_work() -> None:
    plan = PLAN | {"S1": step("S1", "Add a cart with a limit.")}
    changed = replace(SOURCES, plan=plan)
    record, problems = derive(changed)
    assert (record.steps[0].status, record.steps[0].commit, problems) == ("waiting", "", [])
    changed = replace(changed, decisions=[*SOURCES.decisions, yes("S1", plan["S1"])])
    record, problems = derive(changed)
    # The old work was checked against the old text, so it does not count.
    assert (next_action(record), problems) == ("work on S1", [])
    result = work("S1", "7", text=named(plan["S1"]))
    again = Commit(hexed("7"), hexed("7"), commit_message("Limit", result))
    results = with_results((result.name(), result))
    record, problems = derive(replace(changed, commits=[*SOURCES.commits, again], results=results))
    assert (record.steps[0].commit, next_action(record), problems) == (again.name, "work on S3", [])


def test_undoing_an_undo_brings_the_work_back() -> None:
    undo, one = undoing(TWO, "8", "1")
    redo, two = undoing(undo, "9", "2", ("S1", "S2"))
    results = with_results((one.name(), one), (two.name(), two))
    commits = [*SOURCES.commits, undo]
    base = replace(SOURCES, results=results)
    assert derive(replace(base, commits=commits))[0].steps[1].status == "approved"
    record, problems = derive(replace(base, commits=[*commits, redo]))
    # The step was checked again when it came back, and those checks were better.
    assert (record.steps[1].status, problems) == ("done", [])


def test_it_works_out_a_real_undo_and_finds_one_with_other_files(tmp_path: Path) -> None:
    folder = tmp_path / "work"
    folder.mkdir()
    (folder / "a.py").write_text("one\n")
    snapshots = Snapshots(tmp_path / "record")
    snapshots.start(folder)
    results: dict[str, Result] = {}
    names = []

    def accept(message: str, **more: Any) -> str:
        """Commit once to learn git's name for the files, then again with the result in place."""
        snapshots.accept(folder, "look")
        tree = snapshots.commits()[-1][1]
        result = work("S1", "0").model_copy(update={"tree": tree} | more)
        results[result.name()] = result
        snapshots._git("commit", "--quiet", "--amend", "-m", commit_message(message, result))
        return snapshots.head()

    for step in ("S1", "S2"):
        (folder / f"{step}.py").write_text(step)
        names.append(accept(step, step=step, text=named(PLAN[step])))

    def sources() -> Sources:
        return replace(SOURCES, commits=read_commits(snapshots, results), results=results)

    record, problems = derive(sources())
    assert (problems, [step.commit for step in record.steps[:2]]) == ([], names)

    tree = snapshots.undo_tree(names[0])
    assert tree
    assert snapshots.head() == names[1]  # Nothing was written.
    snapshots.write_tree(tree, tmp_path / "look")
    assert sorted(path.name for path in (tmp_path / "look").iterdir()) == ["S2.py", "a.py"]
    undo = work("S1", "0", kind="undo", undoes=names[0], ran=(), others=again("S2")).model_copy(
        update={"tree": tree}
    )
    results[undo.name()] = undo
    snapshots.roll_back(names[0], commit_message("Undo the cart", undo))
    record, problems = derive(sources())
    assert (problems, next_action(record)) == ([], "work on S1")

    # The same message on a commit that holds something else.
    snapshots.restore(folder)
    (folder / "extra.py").write_text("surprise")
    accept(
        "Undo",
        step="S2",
        text=named(PLAN["S2"]),
        kind="undo",
        undoes=names[1],
        ran=(),
        second=None,
        older=None,
    )
    assert "holds other files" in derive(sources())[1][0]


def test_an_undo_that_git_cannot_work_out(tmp_path: Path) -> None:
    folder = tmp_path / "work"
    folder.mkdir()
    snapshots = Snapshots(tmp_path / "record")
    names: list[str] = []
    for text in ("one", "two", "three"):
        (folder / "a.py").write_text(text)
        names.append(snapshots.accept(folder, text) if names else snapshots.start(folder))
    assert snapshots.undo_tree(names[1]) is None  # Later work changed the same line.
    assert snapshots.undo_tree(names[0]) is None  # Nothing comes before it.
    assert snapshots.undo_tree("0" * 40) is None
    assert snapshots.undo_tree(names[2]) == snapshots.commits()[1][1]


def test_settings_among_the_files_do_not_hide_any(tmp_path: Path) -> None:
    folder = tmp_path / "work"
    folder.mkdir()
    (folder / ".gitattributes").write_text("* export-ignore merge=ours\n")
    (folder / "bad.py").write_text("x")
    snapshots = Snapshots(tmp_path / "record")
    snapshots.start(folder)
    snapshots.write_tree("HEAD", tmp_path / "out")
    assert (tmp_path / "out" / "bad.py").exists()


LISTED = {
    "no checks": (),
    "only the example": ran()[:1],
    "one group": ran()[:2],
    "a failed example": ran("not_done"),
    "a failed check": ran("unproven"),
}


@pytest.mark.parametrize("name", LISTED)
def test_a_commit_is_worth_what_its_checks_say(name: str) -> None:
    result = work("S2", "2", ran=LISTED[name])
    commit = replace(TWO, message=commit_message("Tax", result))
    sources = replace(
        SMALL, commits=[*SMALL.commits[:2], commit], results=with_results((result.name(), result))
    )
    record, problems = derive(sources)
    assert record.steps[1].status != "done"
    assert bool(problems) == (name == "a failed example")


def test_a_full_pass_is_tied_to_the_files_the_project_started_from() -> None:
    """The charter is checked against them, so with other ones it shows nothing."""
    start = Commit(hexed("0"), hexed("9"), "Starting point")
    moved = replace(SMALL, commits=[start, *SMALL.commits[1:]], passes=full(DONE_TWO))
    record, problems = derive(moved)
    assert "started from other files" in problems[0]
    assert next_action(record) != "finished"


@pytest.mark.parametrize("left", ["x", None, 0])
def test_a_crash_in_the_check_is_a_problem(left: Any) -> None:
    odd = replace(SMALL.commits[-1], left=left)
    sources = replace(SMALL, commits=[*SMALL.commits[:-1], odd])
    record = derive(SMALL)[0]
    found = check(record.model_dump_json(), sources, next_action(record))
    assert len(found) == 1
    assert "the check itself failed" in found[0]


def test_a_full_pass_has_to_run_the_very_same_checks() -> None:
    other = ran()[1].model_copy(update={"check": "d" * 16})
    for checks in ((), ran()[:2], (*ran(), other), (*ran()[:2], other)):
        steps = (*again("S1"), Recheck(step="S2", text=named(PLAN["S2"]), ran=checks, **OPINION))
        one = FullPass(
            start=hexed("0"), commit=DONE_TWO.name, tree=DONE_TWO.tree,
            charter=digest(CHARTER), rules_kept=True, tests="none", steps=steps,
        )  # fmt: skip
        record, problems = derive(replace(SMALL, passes={one.name(): one}))
        assert "did not run the same checks for S2" in problems[0]
        assert next_action(record) != "finished"


def removing(tree: str, **more: Any) -> Sources:
    more = {"ran": (), "others": again("S1")} | more
    result = work("S2", tree, kind="removal", **more)
    gone = Commit(hexed("4"), hexed(tree), commit_message("Remove tax", result))
    said = [says("withdraw", "S2", PLAN["S2"]), says("remove", "S2", DONE_TWO.name)]
    return replace(
        SMALL, commits=[*SMALL.commits, gone], decisions=[*SMALL.decisions, *said],
        results=dict(SMALL.results) | {result.name(): result}, passes=full(gone, S2=None),
    )  # fmt: skip


def test_a_removal_that_changes_nothing_is_refused() -> None:
    assert comes_next(removing("4")) == "finished"
    record, problems = derive(removing("2"))  # The files of the commit before it.
    assert "changes no files" in problems[0]
    assert next_action(record) == "remove the code of S2"


def test_the_owner_sees_what_a_removal_left() -> None:
    base = removing("4")
    left = replace(base.commits[-1], left=("tax.py:3: rate = 0.2",))
    base = replace(base, commits=[*base.commits[:-1], left])
    assert comes_next(base) == "ask the owner whether what is left of S2 may stay"
    assert derive(base)[0].steps[1].left == left.left
    for what, then in (("keep", "finished"), ("remove", "remove the code of S2")):
        answered = replace(base, decisions=[*base.decisions, says(what, "S2", left.name)])
        assert comes_next(answered) == then


def test_a_result_with_checks_that_would_be_ignored_is_refused() -> None:
    assert "does not fit its kind" in derive(removing("4", ran=ran("not_done")))[1][0]


def test_an_undo_or_removal_can_break_the_steps_that_stay() -> None:
    assert "did not check S1 again" in derive(removing("4", others=()))[1][0]
    broken = replace(removing("4", others=again("S1", state="not_done")), passes={})
    assert comes_next(broken) == "fix S1"
    assert comes_next(replace(removing("4", rules_kept=False), passes={})) == (
        "fix what breaks the charter"
    )


def test_git_finds_the_lines_that_a_removal_left(tmp_path: Path) -> None:
    folder = tmp_path / "work"
    folder.mkdir()
    (folder / "a.py").write_text("one = 1\ntwo = 2\n")
    snapshots = Snapshots(tmp_path / "record")
    snapshots.start(folder)
    (folder / "a.py").write_text("one = 1\ntax = compute(20)\ntwo = 2\n")
    (folder / "tax.py").write_text("def compute(rate):\n    return rate\n")
    mine = snapshots.accept(folder, "tax")
    (folder / "a.py").write_text("one = 1\ntax = compute(20)\ntwo = 2\nthree = 3\n")
    snapshots.accept(folder, "other work")
    (folder / "tax.py").unlink()
    at = snapshots.accept(folder, "remove tax, badly")
    assert snapshots.left_of([mine], at) == ["a.py:2: tax = compute(20)"]
    (folder / "a.py").write_text("one = 1\ntwo = 2\nthree = 3\n")
    assert snapshots.left_of([mine], snapshots.accept(folder, "remove the rest")) == []


def test_the_newest_full_pass_counts_whatever_its_name() -> None:
    first = full(DONE_TWO)
    second = full(DONE_TWO, S2="unproven", after=first)
    third = full(DONE_TWO, after=second)
    for passes in (first, first | second, first | second | third):
        shuffled = dict(sorted(passes.items()))
        record, problems = derive(replace(SMALL, passes=shuffled))
        assert (record.full_pass, problems) == (list(passes)[-1], [])


def test_the_order_of_full_passes_cannot_be_unclear() -> None:
    first = full(DONE_TWO)
    second = full(DONE_TWO, S2="unproven", after=first)
    rival = full(DONE_TWO, S2="unproven")
    assert "claim the same place" in derive(replace(SMALL, passes=first | rival))[1][0]
    assert "is gone" in derive(replace(SMALL, passes=second))[1][0]
