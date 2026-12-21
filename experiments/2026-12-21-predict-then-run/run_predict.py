"""Tests whether predicting what the code does makes a model write better checks. See the README."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from collections import Counter
from itertools import product
from pathlib import Path

import aiohttp

HERE = Path(__file__).parent
FIRST = HERE.parent / "2026-12-21-examples"
sys.path[:0] = [str(FIRST)]

import run_examples as first  # noqa: E402
from fresh_tasks import TASKS  # noqa: E402
from run_tasks import wait_for_gpu  # noqa: E402

from facilitator.verify.reviewer import (  # noqa: E402
    ollama,
    predict_then_run,
    write_checks,
)

Row = first.Row


async def write(arm: str, url: str, rounds: int) -> None:
    saved = HERE / f"checks-{arm}.json"
    rows: list[Row] = json.loads(saved.read_text()) if saved.exists() else []
    limit = asyncio.Semaphore(3)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        ask = ollama(http, url, first.MODEL, think=True, context=first.CONTEXT)
        for seed, task in product(range(1, rounds + 1), TASKS):
            if any((row["seed"], row["task"]) == (seed, task.name) for row in rows):
                continue
            step = first.with_examples(task.name, task.step) if arm == "examples" else task.step
            await wait_for_gpu()
            times = [time.monotonic()]
            uses = await predict_then_run(ask, step, task.files, seed)
            times.append(time.monotonic())
            kept, rejected = await write_checks(ask, step, task.files, seed, uses=uses)
            times.append(time.monotonic())
            row: Row = {"seed": seed, "task": task.name}
            row["uses"] = [vars(use) | {"right": use.right} for use in uses]
            row["checks"] = [vars(check) | {"objection": None} for check in kept]
            row["rejected"] = [vars(check) | {"why": why} for check, why in rejected]
            row["seconds"] = [round(times[1] - times[0], 1), round(times[2] - times[1], 1)]
            await first.run(row, kept, limit)
            rows.append(row)
            saved.write_text(json.dumps(rows, indent=2) + "\n")
            wrong = sum(not use.right for use in uses)
            print(arm, seed, task.name, f"{wrong} of {len(uses)} predictions wrong", flush=True)


def score() -> None:
    work = {item["id"]: item for item in json.loads(first.WORK.read_text())}

    def correct(name: str) -> bool:
        return work[name]["correct"] if name in work else True

    owner = {row["task"]: row for row in json.loads((FIRST / "example-outcomes.json").read_text())}
    print("| Checks | Predicted first | Wrong checks | Caught | Wrong, unproven | Missed ", end="")
    print("| False alarms | Correct, unproven | Correct, passed |")
    print("|---" * 9 + "|")
    missed = []
    for arm, folder in product(("plain", "examples"), (FIRST, HERE)):
        rows: list[Row] = json.loads((folder / f"checks-{arm}.json").read_text())
        wrong = sum(
            any(found[i][0] == "failed" for name, found in row["after"].items() if correct(name))
            for row in rows
            for i in range(len(row["checks"]))
        )
        count: Counter[str] = Counter()
        label = f"{arm} | {'yes' if folder == HERE else 'no'}"
        for task in TASKS:
            sets = [row for row in rows if row["task"] == task.name]
            for name in owner[task.name]["after"]:
                state = first.judge(sets, owner[task.name], name, False, True, False)
                count[f"{'right' if correct(name) else 'wrong'} {state}"] += 1
                if state == "done" and not correct(name):
                    missed.append(f"{label}: {name}")
        cells = ["wrong not_done", "wrong unproven", "wrong done"]
        cells += ["right not_done", "right unproven", "right done"]
        checks = sum(len(row["checks"]) for row in rows)
        print(f"| {label} | {wrong} of {checks} | {' | '.join(str(count[c]) for c in cells)} |")
        if folder == HERE:
            uses = [use for row in rows for use in row["uses"]]
            bad = sum(not use["right"] for use in uses)
            seconds = statistics.median(row["seconds"][0] for row in rows)
            print(f"<!-- {arm}: {bad} of {len(uses)} predictions wrong, {seconds} s to predict -->")
    print("\nMissed:\n" + "\n".join(f"- {line}" for line in missed))


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["write", "score"])
    parser.add_argument("--arm", choices=["plain", "examples"])
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    args = parser.parse_args()
    os.nice(15)  # Give way to other work on this machine.
    if args.stage == "write":
        await write(args.arm, args.url, 3)
    else:
        score()


if __name__ == "__main__":
    asyncio.run(main())
