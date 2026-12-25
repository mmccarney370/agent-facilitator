"""The stop button and the budgets. They sit outside of a run and cut it off.

A run can be cut off at any point and goes on from its last commit, which has a test of its own. So
nothing in here has to know what the run is doing, and nothing in the run can talk it out of
stopping. There are two ways to stop:

- "after this step": the run ends by itself at the next commit, and no work is lost.
- "now": the run is cut off, and with it the agent and every check that is running. Work since the
  last commit is lost.

The button is a file, so it works from another terminal, and it stays pressed until the owner starts
the run again. The time used is kept on the disk every second, so stopping and starting
does not give more of it.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import Callable, Coroutine
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from facilitator import pause

How = Literal["after this step", "now"]


class Button:
    def __init__(self, folder: Path) -> None:
        self._file = folder / "stop"

    def press(self, how: How) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if self.pressed() != "now":  # The stronger one stays.
            _replace(self._file, how)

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


class Clock:
    """The time that a project has used. Kept on the disk, and never set back."""

    def __init__(self, folder: Path, today: Callable[[], str] | None = None) -> None:
        self._file = folder / "time.json"
        self._today = today or (lambda: datetime.now().astimezone().date().isoformat())
        self._last: float | None = None
        self.days: dict[str, float] = {}
        self.commit, self.step = "", 0.0
        if self._file.exists():
            # A file that cannot be read stops the start. It must not turn into "nothing used".
            kept = json.loads(self._file.read_text())
            self.days = {str(day): float(seconds) for day, seconds in kept["days"].items()}
            self.commit, self.step = str(kept["commit"]), float(kept["step"])

    def tick(self, commit: str) -> None:
        """Add the time since the last tick. `commit` is the newest one."""
        now = pause.now()  # A pause of quiet mode is nobody's time.
        spent = 0.0 if self._last is None else now - self._last
        self._last = now
        day = self._today()
        self.days[day] = self.days.get(day, 0) + spent
        if commit != self.commit:
            self.commit, self.step = commit, 0.0
        else:
            self.step += spent
        self._file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        kept = {"days": self.days, "commit": self.commit, "step": self.step}
        _replace(self._file, json.dumps(kept))

    def today(self) -> float:
        return self.days.get(self._today(), 0)

    def over(self, budgets: Budgets) -> str:
        """Which budget is used up, in words. Empty if none is."""
        used = {
            "for one step": (self.step, budgets.step),
            "for one day": (self.today(), budgets.day),
            "for the whole project": (sum(self.days.values()), budgets.whole),
        }
        for what, (seconds, minutes) in used.items():
            if seconds >= minutes * 60:
                return f"the {minutes:g} minutes {what} are used up"
        return ""


def _replace(path: Path, text: str) -> None:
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
    budgets: Budgets,
    newest: Callable[[], str],
    *,
    every: float = 1,
) -> T | Halted:
    """Do a run until it ends, the owner stops it, or a budget is used up.

    `newest` names the last commit. If the button or the clock cannot be read any more, the run is
    cut off too, because then nobody could stop it.
    """
    clock.tick(newest())
    if why := _why(button, clock, budgets, True):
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
            if why := _why(button, clock, budgets, asked_at not in (None, commit)):
                return why
    finally:
        # Every task that the run started, so that no agent and no check goes on without it.
        while left := [one for one in asyncio.all_tasks() - before if not one.done()]:
            for one in left:
                one.cancel()
            with suppress(asyncio.CancelledError):
                await asyncio.gather(*left, return_exceptions=True)


def _why(button: Button, clock: Clock, budgets: Budgets, between_steps: bool) -> Halted | None:
    pressed = button.pressed()
    if pressed == "now" or (pressed and between_steps):
        return Halted("owner", f"you stopped it, {pressed}")
    if over := clock.over(budgets):
        return Halted("budget", over)
    return None
