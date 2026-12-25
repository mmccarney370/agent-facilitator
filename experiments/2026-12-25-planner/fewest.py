"""Up to what group size can a small Python program surely find the fewest payments?

Nothing here is part of the planner. It checks what the scripted example promises to its reader.

python experiments/2026-12-25-planner/fewest.py
"""

from __future__ import annotations

import random
import time
from functools import cache

Balances = tuple[int, ...]  # Whole cents. Who gets money back is above zero. The sum is zero.


def usual(balances: Balances) -> int:
    """The quick way: whoever owes most pays whoever gets most, again and again."""
    left, payments = [one for one in balances if one], 0
    while left:
        low, high = min(left), max(left)
        left.remove(low)
        left.remove(high)
        payments += 1
        if low + high:
            left.append(low + high)
    return payments


def every_way(balances: Balances) -> int:
    """The fewest, by trying each payment that could come next. It rests on no clever idea."""

    @cache
    def fewest(left: Balances) -> int:
        if not left:
            return 0
        first, best = left[0], len(left)
        for n, other in enumerate(left[1:], 1):
            if (first < 0) == (other < 0):
                continue
            # The first one settles with this one, in full or as far as it goes.
            rest = [*left[1:n], *left[n + 1 :], *([first + other] if first + other else [])]
            best = min(best, 1 + fewest(tuple(sorted(rest))))
        return best

    return fewest(tuple(sorted(one for one in balances if one)))


def surely(balances: Balances) -> int:
    """The fewest, from the largest number of groups that are even among themselves."""
    left = [one for one in balances if one]
    many = len(left)
    total, groups = [0] * (1 << many), [0] * (1 << many)
    for who in range(1, 1 << many):
        low = who & -who
        total[who] = total[who ^ low] + left[low.bit_length() - 1]
        best, rest = 0, who
        while rest:
            bit = rest & -rest
            best, rest = max(best, groups[who ^ bit]), rest ^ bit
        groups[who] = best + (total[who] == 0)
    return many - groups[-1] if many else 0


def group(people: int, draw: random.Random) -> Balances:
    """Balances after a few shared costs, in whole tens as on a real trip."""
    owed = [0] * people
    for _ in range(draw.randint(2, people + 2)):
        sharing = draw.sample(range(people), draw.randint(2, people))
        each = draw.randint(1, 6) * 500
        owed[draw.choice(sharing)] += each * len(sharing)
        for one in sharing:
            owed[one] -= each
    return tuple(owed)


def main() -> None:
    draw = random.Random(1)
    print("people  groups  the quick way was not the fewest  the sure way agrees with every way")
    for people, groups in ((3, 3000), (4, 3000), (5, 3000), (6, 2000), (7, 800), (8, 200)):
        drawn = [group(people, draw) for _ in range(groups)]
        fewest = [every_way(one) for one in drawn]
        worse = sum(usual(one) > least for one, least in zip(drawn, fewest, strict=True))
        same = sum(surely(one) == least for one, least in zip(drawn, fewest, strict=True))
        often = f"{worse:6} = {100 * worse / groups:4.1f}%"
        print(f"{people:6}  {groups:6}  {often}  {same:22} of {groups}")
    for people in range(4, 7):
        some = [group(people, draw) for _ in range(20000 if people < 6 else 2000)]
        bad = [one for one in some if 0 not in one and usual(one) > surely(one)]
        if bad:
            one = min(bad, key=lambda b: (sum(map(abs, b)), b))
            print(f"\nSmallest example found, {people} people: {one} in cents.")
            print(f"The quick way needs {usual(one)} payments, and {surely(one)} are enough.")
            break
    print("\npeople  seconds for the sure way, the slowest of 2")
    for people in (10, 12, 14, 16, 18):
        slowest = 0.0
        for _ in range(2):
            balances = [draw.randint(-9999, 9999) or 1 for _ in range(people - 1)]
            began = time.perf_counter()
            surely((*balances, -sum(balances)))
            slowest = max(slowest, time.perf_counter() - began)
        print(f"{people:6}  {slowest:.2f}")


if __name__ == "__main__":
    main()
