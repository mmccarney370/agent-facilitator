"""Tells the owner that a build needs them, has ended, is stuck or was stopped.

A notice holds one of the fixed texts below, and nothing else: not the project's name, not a step,
and nothing that an agent or a model wrote. So `send` takes a kind and no text. The details stay on
this machine, in `facilitator status`.

Only a notice on this desktop is built. A message to a phone would go through another company, so
it has to be turned on by the owner, and it is not built.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Literal, get_args

Kind = Literal["needs you", "ended", "stuck", "stopped", "still waiting", "paused", "signed"]
KINDS: tuple[Kind, ...] = get_args(Kind)
TITLE = "Agent Facilitator"
TEXT: dict[Kind, str] = {
    "needs you": "A build needs your answer. To see it: facilitator status",
    "ended": "A build has ended. To see how: facilitator status",
    "stuck": "A build is stuck and has stopped. To see why: facilitator status",
    "stopped": "A build was stopped before its end. To see why: facilitator status",
    "still waiting": "A build still waits for your answer. To see it: facilitator status",
    "paused": "A build is paused and waits for you. To see why: facilitator status",
    "signed": "Something was signed. If that wasn't you, look at the list: facilitator open",
}
_URGENT: frozenset[Kind] = frozenset({"needs you", "stuck", "still waiting", "paused"})
FIRST = (10.0, 30.0)  # Minutes after the question until the first two reminders.
THEN = 60.0  # And then one each so many minutes, until the owner has answered.


def send(kind: Kind) -> bool:
    """One desktop notice. True if the desktop took it. It never raises and never waits long."""
    program = shutil.which("notify-send")
    if program is None:
        return False
    urgency = "critical" if kind in _URGENT else "normal"
    try:
        done = subprocess.run(  # noqa: S603 - a fixed program with fixed words
            [program, f"--urgency={urgency}", "--app-name", TITLE, TITLE, TEXT[kind]],
            timeout=10, check=False, capture_output=True,
        )  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return False
    return done.returncode == 0


def due() -> Iterator[float]:
    """After how many minutes of waiting each reminder comes: 10, 30, then every hour."""
    yield from FIRST
    at = FIRST[-1]
    while True:
        at += THEN
        yield at


def hours(text: str) -> tuple[int, int] | None:
    """The owner's quiet hours, such as "22-7". None for no such hours."""
    if not text.strip():
        return None
    found = re.fullmatch(r"\s*(\d{1,2})\s*-\s*(\d{1,2})\s*", text)
    if not found or not all(0 <= int(one) <= 23 for one in found.groups()):
        raise ValueError("give the hours without reminders as FROM-TO, such as 22-7")
    return int(found[1]), int(found[2])


def silent(now: datetime, quiet: tuple[int, int] | None) -> bool:
    if quiet is None or quiet[0] == quiet[1]:
        return False
    start, end = quiet
    return start <= now.hour < end if start < end else not end <= now.hour < start


def remind(
    waiting: Callable[[], bool],
    quiet: tuple[int, int] | None = None,
    *,
    tell: Callable[[Kind], object] = send,
    clock: Callable[[], float] = time.monotonic,
    now: Callable[[], datetime] = datetime.now,
    sleep: Callable[[float], None] = time.sleep,
    every: float = 30,
) -> int:
    """Remind the owner until nothing waits any more. Gives the number of reminders sent.

    In the owner's quiet hours nothing is sent. A reminder that fell into them comes once, when
    they are over, and the others of that time are dropped.
    """
    began, told = clock(), 0
    for minutes in due():
        while clock() - began < minutes * 60 or silent(now(), quiet):
            if not waiting():
                return told
            sleep(every)
        if not waiting():
            return told
        if (clock() - began) / 60 < minutes + THEN:  # Not one for each hour that was slept through.
            tell("still waiting")
            told += 1
    return told


def remind_later(project: Path, folder: Path) -> bool:
    """Start the reminders for a project, apart from this program, unless they already run."""
    if os.environ.get("FACILITATOR_NO_REMINDERS"):
        return False
    mark = folder / "reminders.pid"
    try:
        os.kill(int(mark.read_text()), 0)
        return False  # They run.
    except (OSError, ValueError):
        pass
    started = subprocess.Popen(  # noqa: S603 - our own program, with the project's folder
        [sys.executable, "-m", "facilitator.cli", "remind", str(project)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True,
    )  # fmt: skip
    mark.write_text(str(started.pid))
    return True
