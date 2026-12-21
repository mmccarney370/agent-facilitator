"""Decides whether the verifier may act on a project, from stops whose true result is known.

The rule was agreed with the owner before any stop on a real project was judged. It starts in shadow
mode. It may act once it has seen enough correct and wrong work, rejected almost none of the correct
and caught half of the wrong. It goes back to shadow mode if it starts rejecting correct work.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from facilitator.verify.verdict import State

MIN_CORRECT = 20
MAX_REJECTED = 1 / 20
MIN_WRONG = 10
MIN_CAUGHT = 1 / 2
WINDOW = 30
MAX_REJECTED_IN_WINDOW = 1 / 10

# "suite": the project's own older tests broke. "held_back": tests approved by the owner for this
# step, which neither the session nor the verifier saw. "owner": the owner judged it blind.
Source = Literal["suite", "held_back", "owner"]


@dataclass(frozen=True)
class Labelled:
    verdict: State
    correct: bool
    source: Source

    @property
    def rejected(self) -> bool:
        return self.verdict == "not_done"


@dataclass(frozen=True)
class Standing:
    acting: bool
    correct: int
    rejected: int
    wrong: int  # Not counting work that the project's own tests already caught.
    caught: int

    def __str__(self) -> str:
        return (
            f"{'acting' if self.acting else 'shadow mode'}: rejected {self.rejected} of "
            f"{self.correct} correct stops, caught {self.caught} of {self.wrong} wrong ones"
        )


def _count(stops: Sequence[Labelled], acting: bool) -> Standing:
    correct = [stop for stop in stops if stop.correct]
    # The verifier runs the project's tests too, so a break in them says nothing about its skill.
    wrong = [stop for stop in stops if not stop.correct and stop.source != "suite"]
    return Standing(
        acting,
        len(correct),
        sum(stop.rejected for stop in correct),
        len(wrong),
        sum(stop.rejected for stop in wrong),
    )


def standing(stops: Sequence[Labelled]) -> Standing:
    """`stops` are in order, and all judged by the same version of the verifier.

    In shadow mode this counts since the mode began. While acting it counts the latest window.
    """
    acting, since = False, 0
    now = _count([], acting)
    for end in range(1, len(stops) + 1):
        if acting:
            window = [stop for stop in stops[:end] if stop.correct][-WINDOW:]
            now = _count(window, acting)
            if now.rejected > WINDOW * MAX_REJECTED_IN_WINDOW:
                acting, since = False, end
                now = _count([], acting)
        else:
            now = _count(stops[since:end], acting)
            acting = (
                now.correct >= MIN_CORRECT
                and now.rejected <= now.correct * MAX_REJECTED
                and now.wrong >= MIN_WRONG
                and now.caught >= now.wrong * MIN_CAUGHT
            )
            now = _count(stops[since:end], acting)
    return now
