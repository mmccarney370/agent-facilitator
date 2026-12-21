"""Gives Nemotron's saved checks a second look again, this time with thinking.

The checks themselves are not touched. One look takes minutes, so it takes a sample: every wrong
check and 20 fair ones, in random order. The answer key picks the sample. The
model never sees it.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
import sys
import time

import aiohttp
from run_writers import BY_NAME, HERE, WORK, WRITERS

# isort: split
from run_tasks import wait_for_gpu  # run_writers makes this importable.

from facilitator.verify.evidence import RequirementCheck
from facilitator.verify.reviewer import ollama, second_look

CHECKS, LOOKS = HERE / "checks-nemotron.json", HERE / "second-looks-with-thinking.json"


def sample() -> list[tuple[str, bool]]:
    """Each chosen check, and whether it is wrong. The same every time."""
    work = {item["id"]: item["correct"] for item in json.loads(WORK.read_text())}
    wrong: list[str] = []
    fair: list[str] = []
    for row in json.loads(CHECKS.read_text()):
        for i in range(len(row["checks"])):
            right = [found for name, found in row["after"].items() if work.get(name, True)]
            broken = any(found[i][0] == "failed" for found in right)
            (wrong if broken else fair).append(f"{row['seed']}-{row['task']}-{i}")
    pick = random.Random(1)
    chosen = [(key, True) for key in wrong] + [(key, False) for key in pick.sample(fair, 20)]
    pick.shuffle(chosen)
    return chosen


async def look(url: str) -> None:
    looks = json.loads(LOOKS.read_text()) if LOOKS.exists() else {}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        ask = ollama(http, url, WRITERS["nemotron"][0], think=True, context=32768)
        rows = {f"{row['seed']}-{row['task']}": row for row in json.loads(CHECKS.read_text())}
        for key, _ in sample():
            if key in looks:
                continue
            name, i = key.rsplit("-", 1)
            row, item = rows[name], rows[name]["checks"][int(i)]
            await wait_for_gpu()
            check = RequirementCheck(item["requirement"], item["code"])
            began = time.monotonic()
            objection = await second_look(ask, BY_NAME[row["task"]].step, check, row["seed"])
            seconds = round(time.monotonic() - began, 1)
            looks[key] = {"objection": objection, "seconds": seconds}
            LOOKS.write_text(json.dumps(looks, indent=2) + "\n")
    print(len(looks), "looks done")


def score() -> None:
    looks = json.loads(LOOKS.read_text())
    count = {"wrong": [0, 0], "fair": [0, 0]}
    for key, broken in sample():
        kind = "wrong" if broken else "fair"
        count[kind][0] += bool(looks[key]["objection"])
        count[kind][1] += 1
    seconds = sorted(looks[key]["seconds"] for key, _ in sample())
    for kind, (rejected, total) in count.items():
        print(f"rejected {rejected} of {total} {kind} checks")
    print(f"seconds a check: median {seconds[len(seconds) // 2]}, longest {seconds[-1]}")


if __name__ == "__main__":
    os.nice(15)  # Give way to other work on this machine.
    if sys.argv[1:] == ["score"]:
        score()
    else:
        asyncio.run(look("http://127.0.0.1:11435"))
