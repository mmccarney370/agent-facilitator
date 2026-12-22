"""Says whether a score proves a bar, or could just be luck.

A bar counts as met only if a result this good would come up less than 1 time in 20 when the true
rate is no better than the bar. This takes every case to be independent of the others.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

CONFIDENCE = 0.95


def _at_least(hits: int, cases: int, rate: float) -> float:
    """The chance of this many hits or more at a given true rate."""
    return sum(
        math.comb(cases, k) * rate**k * (1 - rate) ** (cases - k) for k in range(hits, cases + 1)
    )


def surely_above(hits: int, cases: int, rate: float) -> bool:
    return cases > 0 and _at_least(hits, cases, rate) <= 1 - CONFIDENCE


def surely_below(misses: int, cases: int, rate: float) -> bool:
    return surely_above(cases - misses, cases, 1 - rate)


def needed(cases: int, rate: float) -> int | None:
    """The fewest hits that prove the bar, or None if there are too few cases to prove it."""
    return next((k for k in range(cases + 1) if surely_above(k, cases, rate)), None)


# The rates that the bets below are laid on, as shares of the bar. Fixed before any use.
_BETS = (0.05, 0.1, 0.2, 0.4, 0.6)


def watched(misses: Iterable[float], rate: float) -> bool:
    """Says whether a live score has proven at any time that misses are rarer than `rate`.

    `surely_below` is for one look at a number of cases fixed ahead. Whoever looks after every case
    gets a lucky pass far too often. This stays right however often one looks, and needs more cases
    for it: 74 without a miss for 1 in 20, and not 59.

    It bets against the bar. If the true rate were at the bar, the stake could not be expected to
    grow, and the chance that it ever reaches twenty times its size is at most 1 in 20.

    Each value is a miss (1) or not (0), or a share of misses. The cases need not be independent.
    The test holds if, whatever came before, the next case would be missed at least as often as the
    bar says. So a pass shows that this was not so for these cases. It says nothing about cases of
    another kind: do not mix easy ones with hard ones, or one project with another. An average at
    the bar is not enough either, because one lucky draw could then decide every case.

    Give every case whose truth is known, in the order they were judged, and start again for each
    version of a model.
    """
    stakes = [1 / len(_BETS)] * len(_BETS)
    for miss in misses:
        if not 0 <= miss <= 1:
            raise ValueError(f"not a share: {miss}")
        stakes = [
            stake * (1 + (1 - bet) * (rate - miss) / (1 - rate))
            for stake, bet in zip(stakes, _BETS, strict=True)
        ]
        if sum(stakes) >= 1 / (1 - CONFIDENCE) - 1e-9:
            return True
    return False
