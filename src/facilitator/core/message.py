"""The one place that writes and reads the lines at the end of our commit messages.

They are the last paragraph, in a fixed order. Whatever comes before is text that anyone may have
written, so nothing there counts, even if it looks the same.
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Lines:
    step: str = ""
    result: str = ""  # The name of the check result that allowed the commit.
    history: str = ""  # The newest digest of the decision history, so that lost entries show.


_LINES = re.compile(
    r"(?:Step: (?P<step>[^\n]+)\nResult: (?P<result>[0-9a-f]{16}))?"
    r"(?:(?(step)\n)History: (?P<history>[0-9a-f]{64}))?"
)


def write(goal: str, lines: Lines) -> str:
    message = "\n".join(
        f"{name}: {value}"
        for name, value in (
            ("Step", lines.step),
            ("Result", lines.result),
            ("History", lines.history),
        )
        if value
    )
    whole = f"{goal.strip() or 'No goal'}\n\n{message}"
    if lines == Lines() or read(whole) != lines:
        raise ValueError(f"these lines could not be read back: {lines}")
    return whole


def read(message: str) -> Lines:
    last = message.rstrip().rpartition("\n\n")[2]
    found = _LINES.fullmatch(last)
    return (
        Lines(**{name: value or "" for name, value in found.groupdict().items()})
        if found
        else Lines()
    )
