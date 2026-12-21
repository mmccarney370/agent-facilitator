"""Says whether a score proves a bar, or could just be luck.

A bar counts as met only if a result this good would come up less than 1 time in 20 when the true
rate is no better than the bar. This takes every case to be independent of the others.
"""

from __future__ import annotations

import math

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
