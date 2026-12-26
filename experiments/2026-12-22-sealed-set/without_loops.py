"""The score of the sealed run without the endless loops, beside the main one. See the README.

    python without_loops.py    # refuses until the score is on GitHub

Written before any piece was drawn. The draw keeps a place for an endless loop, and loops may be
easier to catch. This shows how much of the score rests on them. It changes nothing in the score.
"""

from __future__ import annotations

import json
from typing import Any

import lost_checks
import sealed_verifier as v
from chance import by_task

from facilitator.core.bars import surely_below

Row = dict[str, Any]


def told(tasks: list[Row], key: Row, results: list[Row]) -> list[str]:
    """The small tasks alone, with and without their endless pieces, by the rule that counts."""
    rule = v.RULES[0]
    lines = [
        "| Wrong pieces of the small tasks | Number | Caught | Unproven | Called done "
        "| Surely under 1 in 20, by piece | The stake by task, which has to reach 20 |",
        "|---|---|---|---|---|---|---|",
    ]
    for title, loops in (("All, as in the score", True), ("Without the endless loops", False)):
        ends = []
        for task, result in zip(tasks, results, strict=True):
            mine = [
                work["states"][rule]
                for name, work in result["work"].items()
                if not (key[name]["large"] or key[name]["correct"])
                and (loops or not key[name]["endless"])
            ]
            if result["task"] != task["name"]:
                raise SystemExit("the results do not fit the tasks")
            ends.append(mine)
        every = [end for mine in ends for end in mine]
        money = by_task([(len(mine), mine.count("done")) for mine in ends if mine])
        sure = surely_below(every.count("done"), len(every), 1 / 20)
        cells = [len(every), *(every.count(end) for end in ("not_done", "unproven", "done"))]
        lines.append(
            f"| {title} | {' | '.join(map(str, cells))} | {'yes' if sure else 'NO'} | {money:.1f} |"
        )
    return lines


def main() -> None:
    lost_checks.must_be_published()
    tasks, key = (
        json.loads((lost_checks.SET / f"{name}.json").read_text()) for name in ("tasks", "key")
    )
    folder = lost_checks.SET / "results"
    results = [json.loads((folder / f"{n:03}.json").read_text()) for n in range(1, len(tasks) + 1)]
    print("\n".join(told(tasks, key, results)))


if __name__ == "__main__":
    main()
