"""Whole projects run by their record, with a scripted agent and a real git and store."""

from pathlib import Path

import pytest
from test_session import Scripted, Turn
from test_whole_run import ONE, PLAN, TWO, Run, plainly

from facilitator.core.coordinator import ASK, Ended, run_project
from facilitator.core.history import Choice
from facilitator.core.record import CHECK_ALL
from facilitator.verify.step import digest

BOTH = ONE + TWO


class Project(Run):
    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path, plainly)
        self.suites: list[bool] = []

    async def go(self, turns: list[Turn], *, shadow: bool = False) -> tuple[Ended, Scripted]:
        agent = Scripted(self.work, turns, False)

        async def suite(files: Path) -> bool:
            return self.suites.pop(0) if self.suites else True

        ended = await run_project(
            PLAN, self.work, self.snapshots, agent.open, self.verify, lambda call: "allow",
            self.store, self.run, suite=suite, shadow=shadow, charter=self.charter,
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
    kept.write_text(kept.read_text().replace('"status":"done"', '"status":"approved"', 1))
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
