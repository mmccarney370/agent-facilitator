"""Decides whether the verifier may act on a project, from stops whose true result is known.

Two claims are kept apart. "This setup is good in general" comes from the sealed set, across many
projects. "It can be trusted on this project" comes from this project's own work and says nothing
about any other. It may act only when both hold.

A project has too few wrong stops to prove a rate, so faults are planted in copies of its own
verified work. They prove the rate, for faults of that kind. They may be easier than real ones, so
the two are never added together, and some real wrong stops are needed as well. Those only prove
that it misses fewer than 1 in 5, so the counting goes on for as long as the verifier acts.

The rule was set with the owner before any stop on a real project was judged.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from facilitator.core.bars import watched
from facilitator.verify.verdict import State

MIN_CORRECT = 20
MAX_REJECTED = 1 / 20
# Of the real wrong stops, fewer than this are called done, at 95%. The count is looked at after
# every stop, so it takes 17 without a miss, 29 with one or 40 with two.
MAX_REAL_MISSED = 1 / 5
MIN_CAUGHT = 1 / 2
# Of all planted faults that change what the work does, also those that the project's own tests or
# the owner's examples notice. It is a bar for the whole tool, and those tests are part of it: work
# that breaks them is never called done. The sealed set counts all wrong work in the same way.
MAX_MISSED = 1 / 20
# Good tests alone could meet that with a verifier that notices nothing. So of the planted faults
# that get past them it must also prove what it has to prove on real stops, `MAX_REAL_MISSED` and
# `MIN_CAUGHT`, where work that the tests caught is left out too.
# The latest stops that count while it acts, and the most mistakes allowed among them.
CORRECT_WINDOW, REJECTED_IN_WINDOW = 30, 3
WRONG_WINDOW, MISSED_IN_WINDOW = 20, 1

# "suite": the project's own older tests broke. "held_back": tests approved by the owner for this
# step, which neither the session nor the verifier saw. "owner": the owner judged it blind.
# "planted": a fault put into a copy of verified work, which is shown to change what the work does.
Source = Literal["suite", "held_back", "owner", "planted"]


@dataclass(frozen=True)
class Labelled:
    verdict: State
    correct: bool
    source: Source
    noticed: bool = False  # A planted fault that the project's tests or an example notice.
    # A planted fault that the owner has not settled yet. It counts as called done whatever the
    # verdict was, so that the score cannot be too good and the numbers do not give a verdict away.
    waiting: bool = False

    @property
    def rejected(self) -> bool:
        return self.verdict == "not_done" and not self.waiting

    @property
    def missed(self) -> bool:
        return self.waiting or (self.verdict == "done" and not self.correct)


@dataclass(frozen=True)
class Wrong:
    """How it did on wrong work of one kind."""

    judged: int
    caught: int
    missed: int  # Called done.

    def __str__(self) -> str:
        return f"caught {self.caught} of {self.judged} and called {self.missed} done"


@dataclass(frozen=True)
class Standing:
    acting: bool
    confirmed: bool  # The setup has passed the sealed set.
    correct: int
    rejected: int
    real: Wrong  # Not counting work that the project's own tests already caught.
    planted: Wrong  # All that change what the work does. The 1 in 20 is about these.
    past: Wrong  # Of those, the ones that got past the project's tests and the owner's examples.
    waiting: int  # Of those, the ones that the owner has not settled. They count as called done.

    def __str__(self) -> str:
        sealed = "" if self.confirmed else " This setup has not passed the sealed set."
        return (
            f"{'acting' if self.acting else 'shadow mode'}: rejected {self.rejected} of "
            f"{self.correct} correct stops. Real wrong stops: {self.real}. "
            f"Planted faults: {self.planted}. Of the ones that got past the tests: {self.past}. "
            f"{self.waiting} wait for the owner and count as called done.{sealed}"
        )


def _split(stops: Sequence[Labelled]) -> tuple[list[Labelled], list[Labelled], list[Labelled]]:
    """Correct stops, real wrong ones and planted faults."""
    correct = [stop for stop in stops if stop.correct and stop.source != "planted"]
    wrong = [stop for stop in stops if not stop.correct]
    # The verifier runs the project's tests too, so a break in them says nothing about its skill.
    real = [stop for stop in wrong if stop.source not in ("suite", "planted")]
    return correct, real, [stop for stop in wrong if stop.source == "planted"]


def _wrong(stops: Sequence[Labelled]) -> Wrong:
    return Wrong(len(stops), sum(s.rejected for s in stops), sum(s.missed for s in stops))


def _count(stops: Sequence[Labelled], *, acting: bool, confirmed: bool, recent: bool) -> Standing:
    correct, real, planted = _split(stops)
    if recent:
        correct = correct[-CORRECT_WINDOW:]
        real, planted = real[-WRONG_WINDOW:], planted[-WRONG_WINDOW:]
    rejected = sum(stop.rejected for stop in correct)
    past = [stop for stop in planted if not stop.noticed]
    return Standing(
        acting, confirmed, len(correct), rejected, _wrong(real), _wrong(planted), _wrong(past),
        sum(stop.waiting for stop in planted),
    )  # fmt: skip


def _earned(stops: Sequence[Labelled]) -> bool:
    now = _count(stops, acting=False, confirmed=False, recent=False)
    _, real, planted = _split(stops)
    past = [stop for stop in planted if not stop.noticed]
    return (
        now.correct >= MIN_CORRECT
        and now.rejected <= now.correct * MAX_REJECTED
        and all(one.caught >= one.judged * MIN_CAUGHT for one in (now.real, now.past))
        and watched((stop.missed for stop in real), MAX_REAL_MISSED)
        and watched((stop.missed for stop in past), MAX_REAL_MISSED)
        and watched((stop.missed for stop in planted), MAX_MISSED)
    )


def standing(stops: Sequence[Labelled], *, confirmed: bool) -> Standing:
    """`stops` are in order, from one project, and all judged by the same version of the verifier.

    `confirmed` says whether that version has passed the sealed set. In shadow mode this counts
    since the mode began. While acting it counts the latest windows.
    """
    acting, since = False, 0
    for end in range(1, len(stops) + 1):
        recent = _count(stops[since:end], acting=acting, confirmed=confirmed, recent=True)
        slipping = (
            recent.rejected > REJECTED_IN_WINDOW
            or recent.real.missed > MISSED_IN_WINDOW
            or recent.planted.missed > MISSED_IN_WINDOW
        )
        if acting:
            if slipping:
                acting, since = False, end
            continue
        acting = confirmed and not slipping and _earned(stops[since:end])
    return _count(stops[since:], acting=acting, confirmed=confirmed, recent=acting)
