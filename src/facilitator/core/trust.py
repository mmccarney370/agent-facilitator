"""Decides whether the verifier may act on a project, from stops whose true result is known.

The rule was agreed with the owner before any stop on a real project was judged. It starts in shadow
mode. It may act once it has seen enough correct and wrong work, rejected almost none of the
correct, caught half of the wrong and called almost none of it done. It goes back to shadow mode if
it starts rejecting correct work or calling wrong work done.

The numbers are a minimum and not proof. One miss in 20 fits a true rate well above 1 in 20, so the
counting goes on for as long as the verifier acts.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Literal

from facilitator.verify.verdict import State

MIN_CORRECT = 20
MAX_REJECTED = 1 / 20
MIN_WRONG = 20
MIN_CAUGHT = 1 / 2
MAX_MISSED = 1 / 20
# The latest stops that count while it acts, and the most mistakes allowed among them.
CORRECT_WINDOW, REJECTED_IN_WINDOW = 30, 3
WRONG_WINDOW, MISSED_IN_WINDOW = 20, 1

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

    @property
    def missed(self) -> bool:
        return self.verdict == "done" and not self.correct


@dataclass(frozen=True)
class Standing:
    acting: bool
    correct: int
    rejected: int
    wrong: int  # Not counting work that the project's own tests already caught.
    caught: int
    missed: int  # Wrong work that it called done.

    def __str__(self) -> str:
        return (
            f"{'acting' if self.acting else 'shadow mode'}: rejected {self.rejected} of "
            f"{self.correct} correct stops, caught {self.caught} of {self.wrong} wrong ones and "
            f"called {self.missed} of them done"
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
        sum(stop.missed for stop in wrong),
    )


def _recent(stops: Sequence[Labelled]) -> Standing:
    correct = [stop for stop in stops if stop.correct][-CORRECT_WINDOW:]
    wrong = [stop for stop in stops if not stop.correct and stop.source != "suite"]
    return _count([*correct, *wrong[-WRONG_WINDOW:]], acting=False)


def standing(stops: Sequence[Labelled]) -> Standing:
    """`stops` are in order, and all judged by the same version of the verifier.

    In shadow mode this counts since the mode began. While acting it counts the latest windows.
    """
    acting, since = False, 0
    for end in range(1, len(stops) + 1):
        recent = _recent(stops[since:end])
        slipping = recent.rejected > REJECTED_IN_WINDOW or recent.missed > MISSED_IN_WINDOW
        if acting:
            if slipping:
                acting, since = False, end
            continue
        now = _count(stops[since:end], acting)
        acting = (
            not slipping
            and now.correct >= MIN_CORRECT
            and now.rejected <= now.correct * MAX_REJECTED
            and now.wrong >= MIN_WRONG
            and now.caught >= now.wrong * MIN_CAUGHT
            and now.missed <= now.wrong * MAX_MISSED
        )
    return replace(_recent(stops[since:]), acting=True) if acting else _count(stops[since:], acting)
