"""The stop button and the budgets, around made-up runs, a whole project and a real container."""

import asyncio
import json
import subprocess
import time
from collections.abc import AsyncGenerator, Callable
from pathlib import Path
from typing import Any

import pytest
from test_coordinator import Able, Project
from test_whole_run import ONE

from facilitator.agents.base import AgentEvent
from facilitator.core.control import Budgets, Button, Clock, Halted, Limits, controlled
from facilitator.core.coordinator import run_project
from facilitator.core.store import Store
from facilitator.testing.needs import image_exists
from facilitator.verify.evidence import _run
from facilitator.workspace.snapshots import Snapshots

PLENTY = Limits()
FAST: dict[str, Any] = {"every": 0.01}


class Watched:
    """A run that makes a commit every so often, and notes how it ended."""

    def __init__(self, folder: Path) -> None:
        self.button, self.clock = Button(folder), Clock(folder)
        self.commits = ["start"]
        self.ended = ""
        self.helper_ended = False

    async def helper(self) -> None:
        try:
            await asyncio.sleep(60)
        finally:
            await asyncio.sleep(0.02)  # Cleaning up takes a moment, and is waited for.
            self.helper_ended = True

    async def run(self, steps: int, each: float = 0.05) -> str:
        helper = asyncio.create_task(self.helper())  # Such as a check. Nobody waits for it.
        try:
            for number in range(steps):
                await asyncio.sleep(each)
                self.commits.append(f"c{number}")
            self.ended = "by itself"
            helper.cancel()
            return "finished"
        except asyncio.CancelledError:
            self.ended = "cut off"
            raise

    async def go(self, steps: int, limits: Limits = PLENTY, each: float = 0.05) -> str | Halted:
        return await controlled(
            self.run(steps, each), self.button, self.clock, limits, lambda: self.commits[-1],
            **FAST,
        )  # fmt: skip


async def test_a_run_that_nobody_stops_ends_by_itself(tmp_path: Path) -> None:
    one = Watched(tmp_path)
    assert await one.go(3) == "finished"
    assert one.ended == "by itself"


async def test_now_cuts_it_off_with_everything_that_it_started(tmp_path: Path) -> None:
    one = Watched(tmp_path)
    asyncio.get_running_loop().call_later(0.1, one.button.press, "now")
    began = time.monotonic()
    found = await one.go(1, each=60)
    assert isinstance(found, Halted) and found.by == "owner"
    assert time.monotonic() - began < 2
    assert (one.ended, one.helper_ended, one.commits) == ("cut off", True, ["start"])


async def test_after_this_step_waits_for_the_next_commit(tmp_path: Path) -> None:
    one = Watched(tmp_path)

    def press() -> None:
        assert len(one.commits) == 3  # Two steps are done, and the third is under way.
        one.button.press("after this step")

    asyncio.get_running_loop().call_later(0.5, press)
    found = await one.go(9, each=0.2)
    assert isinstance(found, Halted) and "after this step" in found.why
    assert len(one.commits) == 4


async def test_it_does_not_start_while_the_button_is_pressed(tmp_path: Path) -> None:
    one = Watched(tmp_path)
    one.button.press("after this step")
    assert isinstance(await one.go(1), Halted)
    assert one.ended == ""
    one.button.release()
    assert await one.go(1) == "finished"


def test_the_stronger_stop_stays_and_nonsense_counts_as_now(tmp_path: Path) -> None:
    button = Button(tmp_path)
    assert button.pressed() is None
    button.press("now")
    button.press("after this step")
    assert button.pressed() == "now"
    (tmp_path / "stop").write_text("")
    assert button.pressed() == "now"


@pytest.mark.parametrize(
    ("limits", "what"),
    [
        (Limits(checks=Budgets(step=0.2 / 60)), "for checking one step"),
        (Limits(checks=Budgets(day=0.2 / 60)), "for our checks in one day"),
        (Limits(checks=Budgets(whole=0.2 / 60)), "for our checks of the whole project"),
    ],
)
async def test_a_budget_cuts_it_off_and_starting_again_gives_no_more(
    tmp_path: Path, limits: Limits, what: str
) -> None:
    found = await Watched(tmp_path).go(1, limits, each=60)
    assert isinstance(found, Halted) and found.by == "budget" and what in found.why
    again = Watched(tmp_path)
    assert isinstance(await again.go(1, limits), Halted)
    assert again.ended == ""
    assert await Watched(tmp_path).go(1) == "finished"  # The owner gave more.


def test_each_commit_starts_a_new_step_and_each_day_a_new_day(tmp_path: Path) -> None:
    day = ["2026-12-22"]
    clock = Clock(tmp_path, lambda: day[0])
    clock.tick("a")
    time.sleep(0.05)
    clock.tick("a")
    assert clock.checks.step >= 0.05
    clock.tick("b")
    assert clock.checks.step == 0
    day[0] = "2026-12-23"
    time.sleep(0.05)
    clock.tick("b")
    kept = Clock(tmp_path, lambda: day[0])
    assert (kept.checks, kept.agent) == (clock.checks, clock.agent)
    assert kept.checks.days["2026-12-23"] >= 0.05
    assert "whole project" in kept.over(Limits(checks=Budgets(whole=0.09 / 60)))
    assert kept.over(Limits(checks=Budgets(day=0.09 / 60))) == ""


def test_the_time_of_the_agent_and_of_our_checks_is_never_mixed(tmp_path: Path) -> None:
    clock = Clock(tmp_path)
    clock.tick("a")
    time.sleep(0.05)
    with clock.agents_turn():
        time.sleep(0.1)
    time.sleep(0.05)
    clock.tick("a")
    kept = Clock(tmp_path)
    assert 0.1 <= kept.agent.step < 0.15 and 0.1 <= kept.checks.step < 0.15
    assert (kept.agent.whole, kept.today(kept.agent)) == (kept.agent.step, kept.agent.step)
    little = Budgets(step=0.05 / 60)
    assert kept.over(Limits(agent=little)) == (
        "the 0.000833333 minutes that the agent may work on one step are used up"
    )
    assert "for checking one step" in kept.over(Limits(checks=little))
    clock.next_step()
    assert (clock.agent.step, clock.checks.step) == (0, 0) and clock.agent.whole >= 0.1


def test_a_turn_that_is_cut_off_is_still_the_agents_time(tmp_path: Path) -> None:
    clock = Clock(tmp_path)
    clock.tick("a")
    with pytest.raises(RuntimeError), clock.agents_turn():
        time.sleep(0.05)
        raise RuntimeError
    time.sleep(0.02)
    clock.tick("a")
    assert 0.05 <= clock.agent.step < 0.07 and clock.checks.step >= 0.02


def test_time_from_before_the_two_were_told_apart_gives_nobody_more(tmp_path: Path) -> None:
    old = {"days": {"2026-12-23": 5400.0}, "commit": "a", "step": 1200.0}
    (tmp_path / "time.json").write_text(json.dumps(old))
    clock = Clock(tmp_path, lambda: "2026-12-23")
    assert (clock.agent.step, clock.agent.whole, clock.checks.whole) == (1200, 5400, 0)
    assert "in one day" in clock.over(Limits(agent=Budgets(day=90)))
    clock.tick("a")
    assert Clock(tmp_path).agent.whole == 5400  # Also in the new form.


async def test_a_clock_that_cannot_be_read_stops_the_start(tmp_path: Path) -> None:
    (tmp_path / "time.json").write_text("{")
    with pytest.raises(json.JSONDecodeError):
        Clock(tmp_path)


async def test_it_is_cut_off_when_the_button_cannot_be_watched(tmp_path: Path) -> None:
    one = Watched(tmp_path)
    calls = []

    def newest() -> str:
        calls.append(1)
        if len(calls) > 3:
            raise OSError("the disk is gone")
        return "start"

    with pytest.raises(OSError, match="the disk is gone"):
        await controlled(one.run(1, 60), one.button, one.clock, PLENTY, newest, **FAST)
    assert one.ended == "cut off"


class Slow(Able):
    """Writes half of its work, and then takes long."""

    async def prompt(self, session: str, text: str) -> AsyncGenerator[AgentEvent]:
        if "def two" not in text and text.rfind("Add two.") > text.rfind("Add one."):
            (self.work / "a.py").write_text("half of it")
            await asyncio.sleep(60)
        async for event in super().prompt(session, text):
            yield event


async def test_a_project_that_was_stopped_goes_on_to_the_end(tmp_path: Path) -> None:
    project = Project(tmp_path)
    folder = tmp_path / "store"

    async def suite(files: Path) -> bool:
        return True

    allow: Callable[..., Any] = lambda call: "allow"  # noqa: E731
    agent = Slow(project.work, [])
    run = run_project(
        project.plan, project.work, project.snapshots, agent.open, project.verify, allow,
        project.store, project.run, suite=suite, again=project.again, shadow=False,
        charter=project.charter,
    )  # fmt: skip

    async def press() -> None:
        while (project.work / "a.py").read_text() != "half of it":
            await asyncio.sleep(0.02)
        Button(folder).press("now")

    presser = asyncio.create_task(press())
    found = await controlled(
        run, Button(folder), Clock(folder), PLENTY, project.snapshots.head, every=0.05
    )
    await presser
    assert isinstance(found, Halted)
    assert (project.snapshots.verified / "a.py").read_text() == ONE  # The first step is safe.
    project.store, project.snapshots = Store(folder), Snapshots(tmp_path / "record")
    ended, _ = await project.go()
    assert ended.outcome == "finished"


@pytest.mark.docker
@pytest.mark.skipif(not image_exists(), reason="needs Docker and the sandbox image")
async def test_the_container_of_a_check_is_gone_after_a_stop(tmp_path: Path) -> None:
    mark = f"facilitator-stop-{time.time_ns()}"

    def running() -> bool:
        listed = subprocess.run(
            ["docker", "ps", "--no-trunc", "--format", "{{.Command}}"],
            capture_output=True, text=True, check=True,
        )  # fmt: skip
        return mark in listed.stdout

    button = Button(tmp_path)
    code = f"import time; time.sleep(60)  # {mark}"
    seen = []

    async def press() -> None:
        while not await asyncio.to_thread(running):
            await asyncio.sleep(0.1)
        seen.append(True)
        button.press("now")

    presser = asyncio.create_task(press())
    found = await controlled(
        _run({}, ["python3", "-c", code], "", 60), button, Clock(tmp_path), PLENTY, lambda: "x"
    )
    await presser
    assert isinstance(found, Halted) and seen
    assert not running()
