"""Gives Nemotron's saved checks a second look again, this time with thinking.

The checks themselves are not touched. Nothing here uses the answer key except `score`.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time

import aiohttp
from run_writers import BY_NAME, HERE, WORK, WRITERS, wait_for_gpu

from facilitator.verify.evidence import RequirementCheck
from facilitator.verify.reviewer import ollama, second_look

CHECKS, LOOKS = HERE / "checks-nemotron.json", HERE / "second-looks-with-thinking.json"


async def look(url: str) -> None:
    looks = json.loads(LOOKS.read_text()) if LOOKS.exists() else {}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        ask = ollama(http, url, WRITERS["nemotron"][0], think=True, context=32768)
        for row in json.loads(CHECKS.read_text()):
            for i, item in enumerate(row["checks"]):
                key = f"{row['seed']}-{row['task']}-{i}"
                if key in looks:
                    continue
                await wait_for_gpu()
                check = RequirementCheck(item["requirement"], item["code"])
                began = time.monotonic()
                objection = await second_look(ask, BY_NAME[row["task"]].step, check, row["seed"])
                seconds = round(time.monotonic() - began, 1)
                looks[key] = {"objection": objection, "seconds": seconds}
                LOOKS.write_text(json.dumps(looks, indent=2) + "\n")
    print(len(looks), "looks done")


def score() -> None:
    work = {item["id"]: item["correct"] for item in json.loads(WORK.read_text())}
    looks = json.loads(LOOKS.read_text())
    count = {"wrong": [0, 0], "fair": [0, 0]}
    for row in json.loads(CHECKS.read_text()):
        for i in range(len(row["checks"])):
            right = [found for name, found in row["after"].items() if work.get(name, True)]
            kind = "wrong" if any(found[i][0] == "failed" for found in right) else "fair"
            count[kind][0] += bool(looks[f"{row['seed']}-{row['task']}-{i}"]["objection"])
            count[kind][1] += 1
    seconds = sorted(item["seconds"] for item in looks.values())
    for kind, (rejected, total) in count.items():
        print(f"rejected {rejected} of {total} {kind} checks")
    print(f"seconds a check: median {seconds[len(seconds) // 2]}, longest {seconds[-1]}")


if __name__ == "__main__":
    os.nice(15)  # Give way to other work on this machine.
    if sys.argv[1:] == ["score"]:
        score()
    else:
        asyncio.run(look("http://127.0.0.1:11435"))
