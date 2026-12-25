"""Grades the tries of batches 2 to 15 by both authors' tests. Prints counts, and no task or work.

    python grading.py grade    # right, wrong, or doubted if the two sets of tests differ
    python grading.py count    # the counts of all these batches together, and with batch 1
    python grading.py caught   # later: does an approved example catch it? Changes no grade

It is the grading of `agents.py`, unchanged. That one also wants the approved examples, which don't
exist yet for these batches. So each piece is graded first, and what the examples say is added
later. Neither part looks at the other. See "The grades come before the examples" in the README.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import agents
from sealed_run import put

BATCHES = tuple(f"b{n}" for n in range(2, 16))


def work_of(batch: str) -> list[Path]:
    return sorted((agents.place(batch) / "work").glob("*.json"))


async def grade(batches: tuple[str, ...] = BATCHES) -> None:
    for batch in batches:
        began, examples = time.monotonic(), agents.place(batch) / "examples.json"
        known = examples.exists() and examples.read_text().strip() != "{}"  # Or left by a stop.
        if not known:  # Without them, `caught` stays empty in every piece.
            put(examples, {})
        try:
            print(batch, flush=True)
            await agents.grade(batch)
        finally:
            if not known:
                examples.unlink()
        print(f"{time.monotonic() - began:.0f} s", flush=True)


async def caught(batches: tuple[str, ...] = BATCHES) -> None:
    """What the examples say about work that is graded already."""
    gate = asyncio.Semaphore(3)
    found: Counter[str] = Counter()

    async def one(path: Path, ready: dict[str, dict[str, str]]) -> None:
        row = json.loads(path.read_text())
        examples = ready.get(row["task"])
        if row["label"] not in ("right", "wrong", "doubted") or not examples:
            return
        async with gate:
            ends = await agents.outcomes(row["files"], examples)
        row["caught"] = set(ends.values()) != {"passed"}
        found[f"{row['label']}, {'caught' if row['caught'] else 'not caught'}"] += 1
        put(path, row)

    for batch in batches:
        ready = json.loads((agents.place(batch) / "examples.json").read_text())
        await asyncio.gather(*(one(path, ready) for path in work_of(batch)))
    print(json.dumps(dict(sorted(found.items())), indent=1))


def count(batches: tuple[str, ...]) -> agents.Row:
    """The counts of `agents.py`, over several batches. Each has a task 01, so they get names."""
    rows = []
    for batch in batches:
        for path in work_of(batch):
            row = json.loads(path.read_text())
            if "label" not in row:
                raise SystemExit("grade all of the work first")
            rows.append(row | {"task": f"{batch}/{row['task']}"})
    done = agents.different(rows)
    found = agents.counted(rows)
    return found | {
        "tasks": len({row["task"] for row in rows}),
        "tasks with doubted work": len({r["task"] for r in done if r["label"] == "doubted"}),
        "doubted, different": sum(row["label"] == "doubted" for row in done),
        "correct, by agent": {
            who: sum(r["label"] == "right" and r["agent"] == who for r in done)
            for who in agents.AGENTS
        },
        "wrong, with at most 3 from a task, only finished": sum(
            min(n, agents.MOST_WRONG)
            for n in Counter(
                row["task"] for row in done if row["label"] == "wrong" and agents.finished(row)
            ).values()
        ),
    }


if __name__ == "__main__":
    os.nice(15)
    match sys.argv[1:]:
        case ["grade"]:
            asyncio.run(grade())
        case ["caught"]:
            asyncio.run(caught())
        case ["count"]:
            print("batches 2 to 15:", json.dumps(count(BATCHES), indent=1))
            print("with batch 1:", json.dumps(count(("b1", *BATCHES)), indent=1))
        case _:
            raise SystemExit(__doc__)
