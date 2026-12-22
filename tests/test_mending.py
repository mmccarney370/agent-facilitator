"""Mending a finished step: a fix after later work broke it, and another try that the owner asked
for."""

import itertools
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from test_coordinator import PARTS, Killed, Project, cut, quickly
from test_session import Turn
from test_whole_run import FIRST, ONE, PLAN, SECOND, TWO, agreeing

from facilitator.core.history import OwnerSaid, TryEnded
from facilitator.core.record import MAX_TRIES, Decision
from facilitator.core.store import Store
from facilitator.verify.evidence import RequirementCheck
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.stop import Judged
from facilitator.verify.verdict import Checked, Ran, Verdict, ending, settle
from facilitator.workspace.snapshots import Snapshots

DOUBT = "import a\na.sure"
SURE = "sure = 1\n"
ASK = "ask the owner whether to accept S2 unproven, or to try again"


class Mended(Project):
    """Two checks by the model for each requirement. One for S2 also wants `sure`."""

    def __init__(self, tmp_path: Path, plan: Any = PLAN) -> None:
        super().__init__(tmp_path, plan)
        self.run = quickly

    async def verify(self, step: Step, before: Path, after: Path, claimed: bool) -> Verdict:
        found = []
        for item in step.requirements:
            doubt = DOUBT if item.example == SECOND else item.example
            codes = [item.example, f"{item.example}  # first", f"{doubt}  # second"]
            checks = [RequirementCheck(item.id, code) for code in codes]
            old, new = await self.run(before, checks), await self.run(after, checks)
            for number, (code, a, b) in enumerate(zip(codes, old, new, strict=True)):
                ran = Ran(
                    requirement=item.id, check=digest(code), group=number,
                    source="model" if number else "owner", before=ending(a), after=ending(b),
                )  # fmt: skip
                found.append(Checked(ran, code))
        state = settle(step, [one.ran for one in found])
        reasons = () if state == "done" else ("not shown",)
        return Judged(state, reasons, False, tuple(found), agreeing())

    def answer(self, says: str = "retry", note: str = "") -> None:
        said = Decision.model_validate(
            {"about": "S2", "digest": self.last().full_pass, "says": says, "note": note}
        )
        self.store.history.add(OwnerSaid(decision=said))

    def status(self) -> list[str]:
        return [step.status for step in self.last().steps]

    async def unproven(self) -> None:
        """Up to the question about S2. Its session is asked for tests once, and adds none."""
        ended, _ = await self.go([{"a.py": ONE}, {"a.py": ONE + TWO}, {}])
        assert (ended.outcome, ended.question) == ("needs_owner", ASK)


async def test_a_fix_is_judged_against_the_files_from_before_the_step(tmp_path: Path) -> None:
    """Only one of its two requirements was broken. The other one already holds before the fix."""
    three = "import a\nassert a.three() == 3"
    first = Step(
        "Add one.",
        (
            Requirement("R1", "one() gives 1", example=FIRST),
            Requirement("R2", "three() gives 3", example=three),
        ),
    )
    later = Step("Add two.", (Requirement("R1", "two() gives 2", example=SECOND + "  # plain"),))
    project = Mended(tmp_path, {"S1": replace(first, id="S1"), "S2": replace(later, id="S2")})
    also = "def three():\n    return 3\n"
    ended, _ = await project.go(
        [{"a.py": ONE + also}, {"a.py": TWO + also}, {"a.py": ONE + TWO + also}]
    )
    assert (ended.outcome, project.status()) == ("finished", ["done", "done"])


async def test_a_try_that_proves_the_step_replaces_the_commit(tmp_path: Path) -> None:
    project = Mended(tmp_path)
    await project.unproven()
    before = project.last().steps[1].commit
    project.answer(note="The part about sure matters.")
    ended, agent = await project.go([{"a.py": ONE + TWO + SURE}])
    assert (ended.outcome, project.status()) == ("finished", ["done", "done"])
    assert project.last().steps[1].commit != before
    assert "The part about sure matters." in agent.prompts[0][1]
    assert "two() gives 2" in agent.prompts[0][1]


FAILED: dict[str, list[Turn]] = {
    "still unproven": [{"a.py": ONE + TWO + "x = 1\n"}, {}],
    "wrong now": [{"a.py": ONE}] * 4,
    "nothing changed": [{}, {}],
}


@pytest.mark.parametrize("name", FAILED)
async def test_a_try_that_gives_nothing_better_leaves_everything_as_it_was(
    tmp_path: Path, name: str
) -> None:
    project = Mended(tmp_path)
    await project.unproven()
    before = project.last()
    project.answer()
    ended, _ = await project.go(FAILED[name] * MAX_TRIES)
    # It stops at the limit and asks again. It never takes the answer as accepting the work.
    assert (ended.outcome, ended.question) == ("needs_owner", ASK)
    assert project.last() == before
    assert (project.work / "a.py").read_text() == ONE + TWO
    ends = [one.body for one in project.store.history.read() if isinstance(one.body, TryEnded)]
    assert len(ends) == MAX_TRIES
    # Running it again changes nothing. A new answer gives new tries, or accepts.
    assert (await project.go([]))[0].question == ASK
    project.answer()
    assert project.last().steps[1].tries_left == MAX_TRIES
    project.answer("accept")
    assert (await project.go([]))[0].outcome == "finished"
    assert project.status() == ["done", "unproven"]


async def test_the_same_files_do_not_become_proven_by_new_checks(tmp_path: Path) -> None:
    project = Mended(tmp_path)
    await project.unproven()
    before = project.last()
    project.answer()
    lucky = Project.verify  # Without the check that doubts.
    project.verify = lucky.__get__(project)  # type: ignore[method-assign]
    ended, _ = await project.go([{}] * MAX_TRIES)
    assert (ended.question, project.last()) == (ASK, before)


@pytest.mark.parametrize("answers", [*itertools.product(["accept", "retry"], repeat=3)])
async def test_the_last_answer_counts(tmp_path: Path, answers: tuple[str, ...]) -> None:
    project = Mended(tmp_path)
    await project.unproven()
    for one in answers:
        project.answer(one)
    again = answers[-1] == "retry"
    ended, _ = await project.go([{"a.py": ONE + TWO + SURE}] if again else [])
    assert ended.outcome == "finished"
    assert project.status() == ["done", "done" if again else "unproven"]


GOOD: list[Turn] = [{"a.py": ONE + TWO + SURE}]


@pytest.mark.parametrize("part", range(PARTS))
@pytest.mark.parametrize(("turns", "end"), [(GOOD, "finished"), (FAILED["still unproven"], ASK)])
async def test_a_try_that_was_cut_off_anywhere_goes_on(
    tmp_path: Path, turns: list[Turn], end: str, part: int
) -> None:
    async def started(name: str) -> Mended:
        project = Mended(tmp_path / name)
        await project.unproven()
        project.answer()
        return project

    whole = await started("whole")
    writes = cut(whole, 0)
    await whole.go(turns * (1 if end == "finished" else MAX_TRIES))
    assert len(writes) >= 16
    for after in range(1 + part, len(writes) + 1, PARTS):
        project = await started(str(after))
        cut(project, after)
        with pytest.raises(Killed):
            await project.go(turns * MAX_TRIES)
        project.store = Store(project.folder / "store")
        project.snapshots = Snapshots(project.folder / "record")
        # How many turns are left depends on where it was cut, so the agent always has one.
        ended = await go_on(project, turns)
        where = f"after write {after}, {writes[after - 1]}"
        assert end in (ended.outcome, ended.question), where


async def go_on(project: Mended, turns: list[Turn]) -> Any:
    from test_session import Scripted

    from facilitator.core.coordinator import run_project

    class Tireless(Scripted):
        async def prompt(self, session: str, text: str) -> Any:
            fresh = "could not be shown to hold:\n1." not in text
            self.turns = [turns[0] if fresh else turns[-1] if len(turns) > 1 else {}]
            async for event in super().prompt(session, text):
                yield event

    agent = Tireless(project.work, [])

    async def suite(files: Path) -> bool:
        return True

    allow: Callable[..., Any] = lambda call: "allow"  # noqa: E731
    return await run_project(
        project.plan, project.work, project.snapshots, agent.open, project.verify, allow,
        project.store, project.run, suite=suite, again=project.again, shadow=False,
        charter=project.charter,
    )  # fmt: skip
