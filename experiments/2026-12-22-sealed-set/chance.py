"""The chance that the sealed set confirms a verifier, for several true miss rates.

    python chance.py

Two tests, and both have to pass. By piece: the exact test in `facilitator.core.bars`. By task: a
bet on each task, which stays right when the misses of one task come together.
"""

import random
from collections.abc import Sequence

from facilitator.core.bars import surely_below

BAR, STAKE, MOST = 0.05, 0.9, 3
RUNS = 4000
# How many wrong pieces a task gives: the share of tasks with 1, 2 and 3.
MIXES = {"all with 3": (0, 0, 1), "mixed": (0.15, 0.25, 0.6), "many small": (0.4, 0.3, 0.3)}
Task = tuple[int, int]  # Wrong pieces, and how many of them were missed.


def by_task(tasks: Sequence[Task]) -> float:
    """What the stake has grown to. At twenty or more, the bar is proven.

    At a true rate of the bar or more, no bet is expected to win. Even three misses in one task
    leave a tenth of the stake.
    """
    money = 1.0
    for wrong, missed in tasks:
        money *= 1 + STAKE * (BAR * wrong - missed) / (MOST * (1 - BAR))
    return money


def drafted(tasks: Sequence[Task], *, whole: bool) -> float:
    """The test in the first draft, by the share of each task's pieces that were missed.

    The draft did not say how the stake is counted. With `whole` a lost task takes all of it, as in
    `facilitator.core.bars`. Without, it takes 95%, as in the sums behind the draft's table.
    """
    money = 1.0
    for wrong, missed in tasks:
        money *= 1 + (BAR - missed / wrong) / (1 - BAR if whole else 1)
    return money


def draw(
    rng: random.Random, tasks: int, mix: Sequence[float], rate: float, lost: float
) -> list[Task]:
    """`lost` is the share of the misses that come as whole tasks."""
    found = []
    for wrong in rng.choices((1, 2, 3), weights=mix, k=tasks):
        gone = rng.random() < rate * lost
        single = rate * (1 - lost) / (1 - rate * lost)  # So that the rate is exactly `rate`.
        missed = wrong if gone else sum(rng.random() < single for _ in range(wrong))
        found.append((wrong, missed))
    return found


def main() -> None:
    one = [(1, 1), *[(3, 0)] * 149]
    print("149 perfect tasks, and one with a single wrong piece that is missed:")
    print(f"- draft, lost task takes all: {drafted(one, whole=True):.1f}")
    print(f"- draft, lost task takes 95%: {drafted(one, whole=False):.1f}")
    print(f"- new: {by_task(one):.1f}. It takes 20 to pass.\n")
    for tasks in (120, 150):
        print(
            f"{tasks} tasks. Passes: by piece / draft, all / draft, 95% / new by task / new, both"
        )
        for name, mix in MIXES.items():
            for lost in (0.0, 0.5, 1.0):
                for rate in (0.01, 0.02, 0.03, 0.05):
                    rng = random.Random(f"{tasks} {name} {lost} {rate}")
                    counts = [0] * 5
                    for _ in range(RUNS):
                        run = draw(rng, tasks, mix, rate, lost)
                        piece = surely_below(sum(m for _, m in run), sum(w for w, _ in run), BAR)
                        new = by_task(run) >= 20
                        passed = (
                            piece, drafted(run, whole=True) >= 20,
                            drafted(run, whole=False) >= 20, new, piece and new,
                        )  # fmt: skip
                        counts = [a + b for a, b in zip(counts, passed, strict=True)]
                    shares = " / ".join(f"{count / RUNS:.1%}" for count in counts)
                    print(f"- {name}, {lost:.0%} in clumps, {rate:.0%}: {shares}")


if __name__ == "__main__":
    main()
