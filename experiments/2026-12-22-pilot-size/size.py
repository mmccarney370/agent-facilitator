# mypy: disable-error-code="import-not-found,import-untyped"
"""How large must the pilot and the main study be? The spreads are made up. Nothing was measured.

Needs numpy and scipy, which this project does not install.
"""

from __future__ import annotations

from typing import Any

import numpy as np
from scipy import stats

DICE = np.random.default_rng(20261222)
RUNS, PILOTS = 40_000, 60_000
SIZES = (6, 9, 11, 15, 20, 30, 40, 60)
SPREADS = (5, 10, 15)


def shown(projects: int, gain: float, spread: float) -> float:
    """How often the rule says "helps": at least 5 more in 100, and the interval above zero."""
    found = DICE.normal(gain, spread, (RUNS, projects))
    middle = found.mean(1)
    half = stats.t.ppf(0.975, projects - 1) * found.std(1, ddof=1) / projects**0.5
    return float(((middle >= 5) & (middle - half > 0)).mean())


def needed(gain: float, spread: float) -> int:
    return next(n for n in range(4, 300) if shown(n, gain, spread) >= 0.8)


def share(level: Any) -> Any:
    return 1 / (1 + np.exp(-level))


def pilot(level: float, between: float, projects: int, reuse: bool) -> tuple[float, float]:
    """How often the agent passes the first test, and the spread that the pilot then finds.

    The first test is one run on 3 projects. The pilot runs arms B and C twice on each project.
    """
    base = DICE.normal(level, between, (PILOTS, projects))
    gain = DICE.normal(0.4, 0.4, (PILOTS, projects))
    first = share(base[:, :3] + DICE.normal(0, 0.5, (PILOTS, 3)))
    average = first.mean(1)
    passed = (average >= 0.2) & (average <= 0.85) & ((first < 0.1).sum(1) < 2)

    def twice(levels: Any) -> Any:
        return share(levels[..., None] + DICE.normal(0, 0.5, (*levels.shape, 2))).mean(-1) * 100

    spread = (twice(base + gain) - twice(base)).std(1, ddof=1)
    kept = spread[passed] if reuse else spread
    return float(passed.mean()), float((kept**2).mean() ** 0.5)


def main() -> None:
    print("Chance that the study shows it, by true gain, spread between projects, and projects")
    print("gain spread " + "".join(f"{n:>6}" for n in SIZES))
    for gain in (0, 5, 8, 10):
        for spread in SPREADS:
            row = "".join(f"{shown(n, gain, spread):6.0%}" for n in SIZES)
            print(f"{gain:>4} {spread:>6} {row}")
    print("\nProjects for a chance of 80%")
    for gain in (8, 10):
        for spread in SPREADS:
            print(f"gain {gain:>2}, spread {spread:>2}: {needed(gain, spread)}")
    print("\nThe spread that a pilot finds, with 3 projects of the first test against all fresh")
    for level in (-1, 0, 1, 1.5):
        for between in (0.8, 1.5):
            _, fresh = pilot(level, between, 8, reuse=False)
            passes, eight = pilot(level, between, 8, reuse=True)
            _, six = pilot(level, between, 6, reuse=True)
            print(
                f"level {level:>4}, between {between}: passes {passes:4.0%}, "
                f"8 projects {eight / fresh:.3f} times, 6 projects {six / fresh:.3f} times"
            )
    print("\nHow far off that is in 8 of 10 pilots, and the safe factor on the study's projects")
    for projects in (6, 8, 11):
        free = projects - 1
        low, high = (stats.chi2.ppf([0.1, 0.9], free) / free) ** 0.5
        print(f"{projects:>2}: {low:.2f} to {high:.2f}, {free / stats.chi2.ppf(0.2, free):.2f}")


if __name__ == "__main__":
    main()
