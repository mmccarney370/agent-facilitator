"""The stop button and the budgets. They sit outside of a run and cut it off.

A run can be cut off at any point and goes on from its last commit, which has a test of its own. So
nothing in here has to know what the run is doing, and nothing in the run can talk it out of
stopping. There are two ways to stop:

- "after this step": the run ends by itself at the next commit, and no work is lost.
- "now": the run is cut off, and with it the agent and every check that is running. Work since the
  last commit is lost, unless the agent had finished it and it only waited for its check.

The button is a file, so it works from another terminal, and it stays pressed until the owner starts
the run again. The time used is kept on the disk every second, so stopping and starting
does not give more of it. The agent and our checks each have a time of their own.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable, Coroutine, Iterator
from contextlib import contextmanager, suppress
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from facilitator import pause

How = Literal["after this step", "now"]


class Button:
    def __init__(self, folder: Path) -> None:
        self._file = folder / "stop"

    def press(self, how: How) -> None:
        if self.pressed() != "now":  # The stronger one stays.
            replace_text(self._file, how)

    def pressed(self) -> How | None:
        try:
            text = self._file.read_text()
        except FileNotFoundError:
            return None
        except OSError:
            return "now"
        # Something is there and cannot be understood, so it is taken for the stronger one.
        return "after this step" if text == "after this step" else "now"

    def release(self) -> None:
        """Only for the owner's own command to start."""
        self._file.unlink(missing_ok=True)


@dataclass(frozen=True)
class Budgets:
    """In minutes of a run. Time that nothing runs is free."""

    step: float = 180  # Since the last commit, with every try and restart.
    day: float = 480
    whole: float = 2400


@dataclass(frozen=True)
class Limits:
    """Two of each, so that slow checking never uses up the agent's time, nor the other way."""

    agent: Budgets = Budgets()
    checks: Budgets = Budgets()


Who = Literal["agent", "checks"]
_FOR: dict[Who, tuple[str, str, str]] = {
    "agent": (
        "that the agent may work on one step", "that the agent may work in one day",
        "that the agent may work on the whole project",
    ),
    "checks": (
        "for checking one step", "for our checks in one day", "for our checks of the whole project",
    ),
}  # fmt: skip


@dataclass
class Used:
    """In seconds."""

    days: dict[str, float] = field(default_factory=dict)
    step: float = 0.0

    @property
    def whole(self) -> float:
        return sum(self.days.values())


class Clock:
    """The time that a project has used, that of the agent and that of our checks apart. Kept on the
    disk, and never set back. Whatever is not the agent's turn is ours."""

    def __init__(self, folder: Path, today: Callable[[], str] | None = None) -> None:
        self._file = folder / "time.json"
        self._today = today or (lambda: datetime.now().astimezone().date().isoformat())
        self._last: float | None = None
        self._now: Who = "checks"
        self.agent, self.checks = Used(), Used()
        self.commit = ""
        if self._file.exists():
            # A file that cannot be read stops the start. It must not turn into "nothing used".
            kept = json.loads(self._file.read_text())
            self.commit = str(kept["commit"])
            if "days" in kept:
                # From before the two were counted apart. All of it stays the agent's, so that
                # nobody gets more time by it than the owner signed.
                self.agent = _used(kept)
            else:
                self.agent, self.checks = _used(kept["agent"]), _used(kept["checks"])

    def tick(self, commit: str) -> None:
        """Add the time since the last tick. `commit` is the newest one."""
        now = pause.now()  # A pause of quiet mode is nobody's time.
        spent = 0.0 if self._last is None else now - self._last
        self._last = now
        day, used = self._today(), self.agent if self._now == "agent" else self.checks
        used.days[day] = used.days.get(day, 0) + spent
        used.step += spent
        if commit != self.commit:
            self.commit = commit
            self.agent.step = self.checks.step = 0.0
        self._keep()

    def _keep(self) -> None:
        kept = {"commit": self.commit, "agent": asdict(self.agent), "checks": asdict(self.checks)}
        replace_text(self._file, json.dumps(kept))

    @contextmanager
    def agents_turn(self) -> Iterator[None]:
        """What passes in here is the agent's time."""
        self.tick(self.commit)
        self._now = "agent"
        try:
            yield
        finally:
            self.tick(self.commit)
            self._now = "checks"

    def next_step(self) -> None:
        """What comes now is about another step, without a commit in between."""
        self.tick(self.commit)
        self.agent.step = self.checks.step = 0.0
        self._keep()

    def today(self, used: Used) -> float:
        return used.days.get(self._today(), 0)

    def over(self, limits: Limits) -> str:
        """Which limit is reached, in words. Empty if none is."""
        both: tuple[tuple[Who, Used, Budgets], ...] = (
            ("agent", self.agent, limits.agent), ("checks", self.checks, limits.checks),
        )  # fmt: skip
        for who, used, most in both:
            seconds = (used.step, self.today(used), used.whole)
            minutes = (most.step, most.day, most.whole)
            for spent, may, what in zip(seconds, minutes, _FOR[who], strict=True):
                if spent >= may * 60:
                    return f"the {may:g} minutes {what} are used up"
        return ""


def _used(kept: dict[str, Any]) -> Used:
    return Used({str(day): float(n) for day, n in kept["days"].items()}, float(kept["step"]))


def replace_text(path: Path, text: str) -> None:
    """Never leaves half a file, whenever it is cut off."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    part = path.with_name(f"{path.name}.part")
    with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
        file.write(text)
    part.replace(path)


@dataclass(frozen=True)
class Halted:
    """A run that was cut off from outside."""

    by: Literal["owner", "budget"]
    why: str


async def controlled[T](
    run: Coroutine[Any, Any, T],
    button: Button,
    clock: Clock,
    limits: Limits,
    newest: Callable[[], str],
    *,
    every: float = 1,
) -> T | Halted:
    """Do a run until it ends, the owner stops it, or a time limit is reached.

    `newest` names the last commit. If the button or the clock cannot be read any more, the run is
    cut off too, because then nobody could stop it.
    """
    clock.tick(newest())
    if why := _why(button, clock, limits, True):
        run.close()
        return why
    asked_at: str | None = None  # The newest commit when the owner asked to stop after the step.
    before = asyncio.all_tasks()
    work = asyncio.create_task(run)
    try:
        while True:
            done, _ = await asyncio.wait({work}, timeout=every)
            if done:
                return work.result()
            commit = await asyncio.to_thread(newest)
            clock.tick(commit)
            if button.pressed() and asked_at is None:
                asked_at = commit
            if why := _why(button, clock, limits, asked_at not in (None, commit)):
                return why
    finally:
        # Every task that the run started, so that no agent and no check goes on without it.
        while left := [one for one in asyncio.all_tasks() - before if not one.done()]:
            for one in left:
                one.cancel()
            with suppress(asyncio.CancelledError):
                await asyncio.gather(*left, return_exceptions=True)


def _why(button: Button, clock: Clock, limits: Limits, between_steps: bool) -> Halted | None:
    pressed = button.pressed()
    if pressed == "now" or (pressed and between_steps):
        return Halted("owner", f"you stopped it, {pressed}")
    if over := clock.over(limits):
        return Halted("budget", over)
    return None
