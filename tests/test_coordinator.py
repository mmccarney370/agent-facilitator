"""Whole projects run by their record, with a scripted agent and a real git and store."""

import json
import types
from collections.abc import AsyncGenerator, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from test_session import Scripted, Turn
from test_whole_run import ONE, PLAN, TWO, Run, plainly, still

from facilitator.agents.base import AgentEvent
from facilitator.core.coordinator import ASK, Ended, run_project
from facilitator.core.history import Choice
from facilitator.core.record import CHECK_ALL, Record, derive
from facilitator.core.store import Store, charter_text
from facilitator.policy.charter import Charter, Forbidden
from facilitator.verify.evidence import CheckResult, RequirementCheck
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.stop import Again
from facilitator.workspace.snapshots import Snapshots

BOTH = ONE + TWO


class Able(Scripted):
    """Does the step that it was asked for last."""

    async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        self.turns = [{"a.py": BOTH if text.rfind("Add two.") > text.rfind("Add one.") else ONE}]
        async for event in super().prompt(session, text):
            yield event


class Project(Run):
    def __init__(self, tmp_path: Path, plan: Mapping[str, Step] = PLAN) -> None:
        super().__init__(tmp_path, plainly)
        self.suites: list[bool] = []
        self.again: Again | None = still
        self.plan = plan
        for id, step in plan.items():
            if step != PLAN[id]:
                self.says(id, digest(step.text()))

    def last(self) -> Record:
        return derive(self.store.sources(self.charter, self.plan, self.snapshots))[0]

    async def go(
        self, turns: list[Turn] | None = None, *, shadow: bool = False
    ) -> tuple[Ended, Scripted]:
        """Without `turns`, the agent does whatever step it is given, and does it right."""
        agent = Able(self.work, []) if turns is None else Scripted(self.work, turns, False)

        async def suite(files: Path) -> bool:
            return self.suites.pop(0) if self.suites else True

        ended = await run_project(
            self.plan, self.work, self.snapshots, agent.open, self.verify, lambda call: "allow",
            self.store, self.run, suite=suite, again=self.again, shadow=shadow,
            charter=self.charter,
        )  # fmt: skip
        assert agent.turns == []
        return ended, agent

    def chosen(self, *, acted: bool) -> list[str]:
        """What the coordinator chose, without the choices inside a session."""
        found = [entry.body for entry in self.store.history.read()]
        return [
            one.chose
            for one in found
            if isinstance(one, Choice) and "record" in one.state and one.acted == acted
        ]


async def test_a_project_runs_until_it_is_finished(tmp_path: Path) -> None:
    project = Project(tmp_path)
    ended, agent = await project.go([{"a.py": ONE}, {"a.py": BOTH}])
    assert ended.outcome == "finished"
    assert agent.started == 1  # One long session for both steps.
    assert project.chosen(acted=True) == ["work on S1", CHECK_ALL, "finished"]
    # Started again, it does nothing.
    ended, agent = await project.go([])
    assert (ended.outcome, agent.started) == ("finished", 0)


async def test_it_fixes_a_step_that_later_work_broke(tmp_path: Path) -> None:
    project = Project(tmp_path)
    ended, agent = await project.go([{"a.py": ONE}, {"a.py": TWO}, {"a.py": BOTH}])
    assert ended.outcome == "finished"
    want = ["work on S1", CHECK_ALL, "fix S1", CHECK_ALL, "finished"]
    assert project.chosen(acted=True) == want
    assert "something later broke it" in agent.prompts[-1][1]
    assert "- R1: one() gives 1" in agent.prompts[-1][1]


async def test_two_steps_that_keep_breaking_each_other_end_with_the_owner(tmp_path: Path) -> None:
    turns: list[Turn] = [{"a.py": text} for text in (ONE, TWO, ONE, TWO, ONE, TWO)]
    ended, _ = await Project(tmp_path).go(turns)
    assert ended.outcome == "needs_owner"
    assert "S1 was fixed 2 times" in ended.question


async def test_it_does_not_finish_while_the_projects_own_tests_fail(tmp_path: Path) -> None:
    project = Project(tmp_path)
    project.suites = [False]
    ended, _ = await project.go([{"a.py": ONE}, {"a.py": BOTH}])
    assert ended.outcome == "needs_owner"
    assert "own tests, which fail" in ended.question


async def test_a_step_that_was_not_approved_is_not_started(tmp_path: Path) -> None:
    project = Project(tmp_path)
    project.says("S2", digest(PLAN["S2"].text()), "withdraw")
    project.says("S1", digest("an older text"))
    ended, agent = await project.go([])
    assert (ended.outcome, ended.question) == ("needs_owner", "ask the owner about S1")
    assert agent.started == 0


async def test_an_approval_withdrawn_during_a_session_stops_it(tmp_path: Path) -> None:
    project = Project(tmp_path)
    verify = project.verify

    async def and_withdraw(*args):  # type: ignore[no-untyped-def]
        project.says("S2", digest(PLAN["S2"].text()), "withdraw")
        return await verify(*args)

    project.verify = and_withdraw  # type: ignore[method-assign]
    ended, _ = await project.go([{"a.py": ONE}])  # It is never told to do S2.
    assert ended.outcome == "finished"


async def test_a_kept_record_that_differs_ends_with_the_owner(tmp_path: Path) -> None:
    project = Project(tmp_path)
    await project.go([{"a.py": ONE}, {"a.py": BOTH}])
    kept = tmp_path / "store" / "record" / "record.json"
    old, new = r"\"status\":\"done\"", r"\"status\":\"approved\""
    assert old in kept.read_text()
    kept.write_text(kept.read_text().replace(old, new, 1))
    ended, agent = await project.go([])
    assert (ended.outcome, agent.started) == ("needs_owner", 0)
    assert "S1, status" in ended.question
    assert project.chosen(acted=True)[-1] == ASK


async def test_a_stuck_step_ends_the_run(tmp_path: Path) -> None:
    ended, _ = await Project(tmp_path).go([{"a.py": f"x = {n}"} for n in range(4)])
    assert ended.outcome == "stuck"
    assert ended.question


async def test_shadow_mode_follows_the_plan_and_only_notes_the_choice(tmp_path: Path) -> None:
    project = Project(tmp_path)
    ended, _ = await project.go([{"a.py": "wrong"}, {"a.py": BOTH}], shadow=True)
    assert ended.outcome == "steps_done"
    assert project.chosen(acted=True) == []
    # It would have stopped after the first step, whose checks failed.
    assert project.chosen(acted=False)[:2] == ["work on S1", ASK]


@pytest.mark.parametrize("shadow", [True, False])
async def test_the_session_never_hears_of_the_record(tmp_path: Path, shadow: bool) -> None:
    _, agent = await Project(tmp_path).go([{"a.py": ONE}, {"a.py": BOTH}], shadow=shadow)
    assert not any("record" in text for _, text in agent.prompts)


async def test_it_goes_on_after_the_owner_approves(tmp_path: Path) -> None:
    project = Project(tmp_path)
    project.says("S2", digest("an older text"))
    ended, _ = await project.go()
    assert ended.question == "ask the owner about S2"
    assert (await project.go())[0].question == "ask the owner about S2"  # Still no answer.
    project.says("S2", digest(PLAN["S2"].text()))
    assert (await project.go())[0].outcome == "finished"


async def test_it_goes_on_after_the_owner_signs_another_charter(tmp_path: Path) -> None:
    project = Project(tmp_path)
    await project.go()
    project.charter = Charter(forbidden=(Forbidden(name="No threes", text="return 3"),))
    assert (await project.go())[0].question == "ask the owner about the charter"
    project.says("charter", digest(charter_text(project.charter)))
    assert (await project.go())[0].outcome == "finished"


async def test_it_goes_on_after_the_owner_changes_the_plan(tmp_path: Path) -> None:
    project = Project(tmp_path)
    await project.go()
    new = replace(PLAN["S2"], goal="Add two. Keep it short.")
    project.plan = {"S1": PLAN["S1"], "S2": new}
    assert (await project.go())[0].question == "ask the owner about S2"


@pytest.mark.parametrize(
    ("answer", "question"), [("keep", ""), ("remove", "remove the code of S2")]
)
async def test_it_goes_on_after_a_step_is_withdrawn(
    tmp_path: Path, answer: str, question: str
) -> None:
    project = Project(tmp_path)
    await project.go()
    project.says("S2", digest(PLAN["S2"].text()), "withdraw")
    ended, _ = await project.go()
    assert ended.question == "ask the owner whether to keep the code of S2"
    commit = next(step.commit for step in project.last().steps if step.id == "S2")
    project.says("S2", digest(commit), answer)
    ended, _ = await project.go()
    assert ended.question.startswith(question)
    assert ended.outcome == ("needs_owner" if question else "finished")


async def test_it_goes_on_after_the_owner_accepts_unproven_work(tmp_path: Path) -> None:
    vague = replace(PLAN["S2"], requirements=(Requirement("R1", "two() gives 2"),))
    project = Project(tmp_path, {"S1": PLAN["S1"], "S2": vague})
    ended, _ = await project.go()
    assert ended.question == "ask the owner whether to accept S2 unproven, or to try again"
    project.says("S2", project.last().full_pass, "accept")
    assert (await project.go())[0].outcome == "finished"


class Killed(BaseException):
    """The power went out."""


def cut(project: Project, after: int) -> list[str]:
    """Stop the run right after its nth write, to the disk or to git."""
    writes: list[str] = []

    def watch(owner: Any, name: str, counts: Any = lambda args: True) -> None:
        real = getattr(owner, name)

        def write(*args: Any) -> Any:
            result = real(*args)
            if counts(args):
                writes.append(f"{name} {args[0] if isinstance(args[0], str) else ''}")
                if len(writes) == after:
                    raise Killed
            return result

        setattr(owner, name, write)

    watch(project.store.history, "add")
    watch(project.store, "_keep")
    watch(project.snapshots, "_git", lambda args: args[0] in ("add", "commit", "reset", "clean"))
    return writes


async def quickly(files: Path, checks: Sequence[RequirementCheck]) -> list[CheckResult]:
    """Runs our own checks right here, because the test below runs a project many times."""
    found = []
    for check in checks:
        module = types.ModuleType("a")
        exec((files / "a.py").read_text(), module.__dict__)
        try:
            exec(check.code.replace("import a\n", ""), {"a": module})
        except Exception as error:
            found.append(CheckResult(check.requirement, "failed", f"FAILED {error!r}"))
        else:
            found.append(CheckResult(check.requirement, "passed"))
    return found


PARTS = 4


@pytest.mark.parametrize("part", range(PARTS))
async def test_a_run_that_was_cut_off_anywhere_goes_on_to_the_end(
    tmp_path: Path, part: int
) -> None:
    whole = Project(tmp_path / "whole")
    whole.run = quickly
    writes = cut(whole, 0)
    assert (await whole.go())[0].outcome == "finished"
    kinds = {"_git commit", "_keep results", "_keep passes", "_keep record", "add "}
    assert kinds <= set(writes)
    for after in range(1 + part, len(writes) + 1, PARTS):
        project = Project(tmp_path / str(after))
        project.run = quickly
        cut(project, after)
        with pytest.raises(Killed):
            await project.go()
        # A new process, with nothing but what is on the disk.
        project.store = Store(project.folder / "store")
        project.snapshots = Snapshots(project.folder / "record")
        ended, _ = await project.go()
        where = f"after write {after}, {writes[after - 1]}"
        assert (ended.outcome, ended.question) == ("finished", ""), where
        assert [step.status for step in project.last().steps] == ["done", "done"], where


@pytest.mark.parametrize("what", ["record", "commit", "history", "results"])
async def test_a_past_that_was_changed_still_stops_it(tmp_path: Path, what: str) -> None:
    project = Project(tmp_path)
    await project.go()
    kept = tmp_path / "store" / "record" / "record.json"
    point = json.loads(kept.read_text())
    if what == "record":
        point["record"] = point["record"].replace('"finished":2', '"finished":1')
    elif what == "results":
        point["results"] = [*point["results"], "f" * 16]
    else:
        point[what] = "f" * 40
    kept.write_text(json.dumps(point))
    # An answer that came later does not hide it.
    project.says("S2", digest(PLAN["S2"].text()))
    for _ in range(2):  # It is not repaired in silence either.
        ended, agent = await project.go([])
        assert (ended.outcome, agent.started) == ("needs_owner", 0)
        assert ended.question


async def test_only_one_run_at_a_time(tmp_path: Path) -> None:
    project = Project(tmp_path)
    with (
        Store(tmp_path / "store").only_run(),
        pytest.raises(RuntimeError, match="another run"),
    ):
        await project.go()
