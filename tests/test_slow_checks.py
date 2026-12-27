"""Checks that take much longer than the work itself. See the incident SLOW-CHECKS."""

import asyncio
import json
from pathlib import Path
from typing import Any, cast

import pytest
from test_build import PLAN, Says, Worker, go, planned, project

from facilitator import cli
from facilitator.agents.turn import TurnLimits
from facilitator.core import build as b
from facilitator.core import session
from facilitator.core.control import Clock, Halted
from facilitator.core.coordinator import Ended
from facilitator.core.modes import FREE
from facilitator.core.session import SessionLimits
from facilitator.core.unchecked import Seen, Unchecked
from facilitator.verify.step import Requirement, Step
from facilitator.verify.stop import Evidence, Judged

__all__ = ["project"]

ONE, TWO = PLAN["steps"]


def limited(**minutes: Any) -> dict[str, Any]:
    return PLAN | {"minutes": minutes}


class Slow(Says):
    def __init__(self, seconds: float) -> None:
        super().__init__()
        self.seconds = seconds
        self.claims: list[bool] = []

    async def __call__(self, step: Any, before: Path, files: Path, claims: bool) -> Judged:
        self.claims.append(claims)
        await asyncio.sleep(self.seconds)
        return await super().__call__()


async def run(
    build: b.Build, folder: Path, seconds: float, worker: Worker | None = None
) -> tuple[Ended | Halted, list[str]]:
    """How it ended, and what the agent was told."""
    worker = worker or Worker(build.work)
    judge: Any = Slow(seconds)
    ended = await build.run(folder, worker.open, lambda _: judge, lambda _: "allow", every=0.02)
    return ended, [text for _, text in worker.prompts]


async def test_slow_checks_use_up_nothing_of_the_agents_time(project: Path) -> None:
    build = planned(project, limited(step=0.4 / 60, day=0.8 / 60, whole=0.8 / 60))
    ended, _ = await run(build, project, 0.6)
    assert isinstance(ended, Ended) and ended.outcome == "steps_done"
    clock = Clock(build.folder)
    assert clock.agent.whole < 0.6 and clock.checks.whole >= 1.2


async def test_a_slow_agent_uses_up_nothing_of_the_time_for_our_checks(project: Path) -> None:
    build = planned(project, limited(step=0.3 / 60, checks={"step": 5 / 60}))
    ended, _ = await run(build, project, 0, Worker(build.work, hangs_on="one"))
    assert isinstance(ended, Halted) and "that the agent may work on one step" in ended.why


async def cut_off(project: Path, plan: dict[str, Any] = PLAN) -> b.Build:
    """The agent has finished step 1, and the time ran out while that was checked."""
    build = planned(project, plan | {"minutes": {"checks": {"step": 0.3 / 60}}})
    ended, told = await run(build, project, 60)
    assert isinstance(ended, Halted) and "for checking one step" in ended.why
    assert len(told) == 1 and not build.status().summary.built
    return build


def signed(build: b.Build, plan: dict[str, Any], **said: Any) -> None:
    build.take_plan(json.dumps(plan), **said)
    for name, text in build.unsigned():
        build.sign(name, text)


async def test_finished_work_is_checked_after_a_cut_off_and_not_done_again(project: Path) -> None:
    build = await cut_off(project)
    signed(build, PLAN)  # The owner gives our checks more time.
    ended, told = await run(build, project, 0)
    assert isinstance(ended, Ended) and ended.outcome == "steps_done"
    assert len(told) == 1 and "Add two." in told[0]  # Only the second step.
    assert [id for id, _, how in build.status().steps if how.startswith("built")] == ["S1", "S2"]
    assert not (build.folder / "unchecked" / "files").exists()


async def test_the_check_after_a_cut_off_hears_what_the_agent_said(project: Path) -> None:
    build = await cut_off(project)
    kept = json.loads((build.folder / "unchecked" / "about.json").read_text())
    assert kept["seen"]["claims_done"] is True and "Add one." in kept["told"]
    signed(build, PLAN)
    judge: Any = Slow(0)
    worker = Worker(build.work)
    await build.run(project, worker.open, lambda _: judge, lambda _: "allow", every=0.02)
    assert judge.claims[0] is True


async def test_work_is_only_checked_as_what_it_was_made_for(project: Path) -> None:
    build = await cut_off(project)
    other = {"goal": "Add one.", "requirements": [{"text": "one() gives 1 or 11"}]}
    signed(build, PLAN | {"steps": [other, TWO]}, said={1: "S1"})
    ended, told = await run(build, project, 0)
    assert isinstance(ended, Ended) and len(told) == 2 and "1 or 11" in told[0]


async def test_half_finished_work_is_still_thrown_away(project: Path) -> None:
    build = planned(project, limited(step=0.3 / 60))
    await run(build, project, 0, Worker(build.work, hangs_on="one"))
    assert (build.work / "a.py").read_text() == "half of it"
    signed(build, PLAN)
    ended, told = await run(build, project, 0)
    assert isinstance(ended, Ended) and len(told) == 2 and "Add one." in told[0]


async def test_work_that_we_stopped_is_not_kept_as_finished(
    project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The agent was silent for too long, so its files may be half done."""
    build = planned(project, PLAN | {"minutes": {"checks": {"step": 0.3 / 60}}})
    short = SessionLimits(turn=TurnLimits(idle=0.1, cancel_grace=0.1))
    monkeypatch.setattr(session, "SessionLimits", lambda: short)
    ended, _ = await run(build, project, 60, Worker(build.work, hangs_on="one"))
    assert isinstance(ended, Halted) and "for checking one step" in ended.why
    assert not (build.folder / "unchecked" / "about.json").exists()
    signed(build, PLAN)
    ended, told = await run(build, project, 0)
    assert isinstance(ended, Ended) and len(told) == 2 and "Add one." in told[0]


async def test_each_step_that_is_looked_at_again_has_the_time_for_one_step(project: Path) -> None:
    three = {"goal": "Add three.", "requirements": [{"text": "three() gives 3"}]}
    build = planned(project, PLAN | {"steps": [ONE, TWO, three]})
    await run(build, project, 0)
    other = {"goal": "Add one.", "requirements": [{"text": "one() gives 1 or 11"}]}
    more = {"minutes": {"checks": {"step": 0.6 / 60}}}
    signed(build, PLAN | {"steps": [other, TWO, three]} | more, said={1: "S1"})

    class Looks(Slow):
        async def again(self, *_: Any) -> Evidence:
            await asyncio.sleep(0.4)  # Twice, so more than one step may take.
            return Evidence()

    worker, judge = Worker(build.work), cast(Any, Looks(0))
    ended = await build.run(project, worker.open, lambda _: judge, lambda _: "allow", every=0.02)
    assert isinstance(ended, Ended) and Clock(build.folder).checks.whole >= 0.8


async def test_a_new_session_hears_the_step_if_the_kept_work_can_not_stay(project: Path) -> None:
    class Hides(Worker):
        async def prompt(self, session: str, text: str) -> Any:
            async for event in super().prompt(session, text):
                (self.work / "random.py").write_text("")  # It hides Python's own.
                yield event

    build = planned(project, PLAN | {"minutes": {"checks": {"step": 0.3 / 60}}})
    await run(build, project, 60, Hides(build.work))
    signed(build, PLAN)

    class Mends(Worker):
        async def prompt(self, session: str, text: str) -> Any:
            (self.work / "random.py").unlink(missing_ok=True)
            async for event in super().prompt(session, text):
                yield event

    ended, told = await run(build, project, 0, Mends(build.work))
    assert isinstance(ended, Ended) and len(told) == 2
    assert "one() gives 1" in told[0] and "The files hold work on this step already." in told[0]
    assert "because of the name of a file" in told[0]


def test_work_that_was_only_half_kept_counts_for_nothing(tmp_path: Path) -> None:
    step = Step("g", (Requirement("R1", "x"),), id="S1")
    seen = Seen("agent", "end_turn", False, True, "", (), ("rm",), 1.5)
    files, work = tmp_path / "new", tmp_path / "work"
    files.mkdir()
    (files / "a.py").write_text("1")
    kept = Unchecked(tmp_path / "kept")
    kept.keep(files, step, "c1", "told", seen)
    assert kept.put_back(step, "c1", work) == ("told", seen)
    assert (work / "a.py").read_text() == "1"
    (tmp_path / "kept" / "about.json").unlink()  # Cut off while it was kept.
    assert kept.put_back(step, "c1", work) is None
    kept.keep(files, step, "c1", "told", seen)
    assert kept.put_back(step, "c2", work) is None  # Something was built since.
    assert kept.put_back(step, "c1", work) is None  # And then it is gone.


async def test_the_time_of_our_checks_is_no_hint_at_a_verdict(project: Path) -> None:
    build = planned(project)
    await go(build, project)
    said = cli.summary(build, FREE)
    assert "The agent worked: 0 minutes today" in said
    hidden = "Our checks: you see their time once nothing runs and you have judged every built step"
    assert hidden in said
    for id in build.to_judge():
        build.judge(id, "right")
    assert "Our checks: 0 minutes today, 0 in all" in cli.summary(build, FREE)
