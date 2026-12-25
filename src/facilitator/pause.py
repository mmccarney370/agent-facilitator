"""A pause that holds the tool's own work, and a clock that does not run while it is held.

Quiet mode closes the gate when somebody else needs the computer. Nothing is stopped and nothing is
thrown away: a request to a model or a run of checks that is under way ends as usual, and the next
one waits at the gate. Only our own work asks the gate. No other program is touched.

Every limit of a run is measured with `now()` from here: the agent's turn, a step, a day, the
project. So the time of a pause counts against nobody.
"""

from __future__ import annotations

import asyncio
import time

_paused = 0.0  # Seconds of all pauses that are over.
_since: float | None = None  # When the pause that is on began.
_count = 0  # How many pauses have begun.


_excused = 0  # How many requests failed for a reason outside the agent's work.


def count() -> int:
    """How many pauses have begun so far, and how many requests were excused.

    Two readings that differ had something between them that is not the agent's failure.
    """
    return _count + _excused


def excuse() -> None:
    """A request of the agent failed for a reason that is not its own, such as a model server
    whose reply could not be read. The turn that this breaks is asked again and not counted."""
    global _excused
    _excused += 1


def now() -> float:
    """Seconds of work. It stands still while a pause is on."""
    held = _paused + (time.monotonic() - _since if _since is not None else 0.0)
    return time.monotonic() - held


class Gate:
    """One for a run. Closed, it holds whatever asks it."""

    def __init__(self) -> None:
        self.why = ""  # Why it is closed. Empty while it is open.
        self.pauses = 0
        self._open = asyncio.Event()
        self._open.set()

    def close(self, why: str) -> None:
        global _since, _count
        if not self.why:
            self.pauses += 1
            _count += 1
            _since = time.monotonic() if _since is None else _since
        self.why = why
        self._open.clear()

    def open(self) -> None:
        global _paused, _since
        if self.why and _since is not None:
            _paused += time.monotonic() - _since
            _since = None
        self.why = ""
        self._open.set()

    def held(self) -> float:
        """For how many seconds it has been closed. 0 while it is open."""
        return time.monotonic() - _since if self.why and _since is not None else 0.0

    async def wait(self) -> None:
        """Returns at once if the gate is open, and otherwise when it opens."""
        await self._open.wait()
