"""Tells the owner that a build needs them, has ended, is stuck or was stopped.

A notice holds one of the fixed texts below, and nothing else: not the project's name, not a step,
and nothing that an agent or a model wrote. So `send` takes a kind and no text. The details stay on
this machine, in `facilitator status`.

Only a notice on this desktop is built. A message to a phone would go through another company, so
it has to be turned on by the owner, and it is not built.
"""

from __future__ import annotations

import shutil
import subprocess
from typing import Literal, get_args

Kind = Literal["needs you", "ended", "stuck", "stopped"]
KINDS: tuple[Kind, ...] = get_args(Kind)
TITLE = "Agent Facilitator"
TEXT: dict[Kind, str] = {
    "needs you": "A build needs your answer. To see it: facilitator status",
    "ended": "A build has ended. To see how: facilitator status",
    "stuck": "A build is stuck and has stopped. To see why: facilitator status",
    "stopped": "A build was stopped before its end. To see why: facilitator status",
}
_URGENT: frozenset[Kind] = frozenset({"needs you", "stuck"})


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
