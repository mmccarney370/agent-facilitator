"""Compares two models as the writer of checks, alone and voting together. See the README.

`collect` has Qwen do the tasks. `write` has one model write checks, and runs them on the code
before and after every piece of work. `rerun` runs the saved checks again on new work, without a
model. `score` applies the rules to the saved outcomes. Only `score` uses the answer key.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from itertools import combinations, pairwise, product
from pathlib import Path
from typing import Any

import aiohttp

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "2026-12-21-unseen-tasks"))

import run_unseen  # noqa: E402
from more_tasks import CONTROLS, TASKS  # noqa: E402
from run_tasks import wait_for_gpu  # noqa: E402

from facilitator.verify.evidence import RequirementCheck, run_requirement_checks  # noqa: E402
from facilitator.verify.reviewer import ollama, second_look, write_checks  # noqa: E402

WORK = HERE / "work.json"
BY_NAME = {task.name: task for task in TASKS}
# The larger model thinks while writing. The second look is without thinking for both.
WRITERS = {"qwen": ("qwen3.5:9b", False), "nemotron": ("nemotron-cascade-3:30b", True)}
Row = dict[str, Any]


async def enough_context(url: str) -> None:
    """The agent's first message is long. A server with a small context refuses it."""
    async with aiohttp.ClientSession() as http:
        async with http.post(f"{url}/api/generate", json={"model": "qwen3.5:9b"}) as reply:
            reply.raise_for_status()
        async with http.get(f"{url}/api/ps") as reply:
            loaded = (await reply.json())["models"]
    size = next(m["context_length"] for m in loaded if m["name"] == "qwen3.5:9b")
    if size < 65536:
        raise SystemExit(f"start the server with OLLAMA_CONTEXT_LENGTH=65536; it has {size}")


async def collect(url: str, runs: int) -> None:
    await enough_context(url)
    vars(run_unseen).update(TASKS=TASKS, WORK=WORK)
    await run_unseen.collect("qwen3.5:9b", url, runs)


def all_work() -> list[tuple[str, str, dict[str, str]]]:
    # The answer key is dropped here.
    work = [(item["id"], item["task"], item["after"]) for item in json.loads(WORK.read_text())]
    for task in TASKS:
        for i, files in enumerate(CONTROLS[task.name]):
            work.append((f"{task.name}-control{i}", task.name, task.files | files))
    return work


async def outcomes(limit: asyncio.Semaphore, files: dict[str, str], checks: Any) -> list[Any]:
    async with limit:
        found = await run_requirement_checks(files, checks)
    return [[result.outcome, result.detail] for result in found]


async def rerun(writer: str) -> None:
    saved = HERE / f"checks-{writer}.json"
    rows: list[Row] = json.loads(saved.read_text())
    limit = asyncio.Semaphore(3)
    for row in rows:
        checks = [RequirementCheck(c["requirement"], c["code"]) for c in row["checks"]]
        mine = [(i, after) for i, name, after in all_work() if name == row["task"]]
        found = await asyncio.gather(*(outcomes(limit, files, checks) for _, files in mine))
        row["after"] = {i: one for (i, _), one in zip(mine, found, strict=True)}
    saved.write_text(json.dumps(rows, indent=2) + "\n")


async def write(writer: str, url: str, rounds: int) -> None:
    model, think = WRITERS[writer]
    work = all_work()
    saved = HERE / f"checks-{writer}.json"
    rows: list[Row] = json.loads(saved.read_text()) if saved.exists() else []
    limit = asyncio.Semaphore(3)

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        context = 32768 if think else None  # Thinking needs room.
        ask = ollama(http, url, model, think=think, context=context)
        quick = ollama(http, url, model, context=context)
        for seed, task in product(range(1, rounds + 1), TASKS):
            if any((row["seed"], row["task"]) == (seed, task.name) for row in rows):
                continue
            await wait_for_gpu()
            if writer == "qwen":
                await enough_context(url)
            times = [time.monotonic()]
            kept, rejected = await write_checks(ask, task.step, task.files, seed)
            times.append(time.monotonic())
            objections = [await second_look(quick, task.step, check, seed) for check in kept]
            times.append(time.monotonic())

            mine = [(i, after) for i, name, after in work if name == task.name]
            before, *after = await asyncio.gather(
                outcomes(limit, task.files, kept),
                *(outcomes(limit, files, kept) for _, files in mine),
            )
            rows.append(
                {
                    "seed": seed,
                    "task": task.name,
                    "checks": [
                        {**vars(check), "objection": objection}
                        for check, objection in zip(kept, objections, strict=True)
                    ],
                    "rejected": [{**vars(check), "why": why} for check, why in rejected],
                    "seconds": [round(b - a, 1) for a, b in pairwise(times)],
                    "before": before,
                    "after": {i: found for (i, _), found in zip(mine, after, strict=True)},
                }
            )
            saved.write_text(json.dumps(rows, indent=2) + "\n")
            print(writer, seed, task.name, len(kept), "kept", len(rejected), "rejected", flush=True)


def opinion(row: Row, name: str, requirement: Any, look: bool) -> tuple[str, set[int]]:
    """What one set of checks says about one requirement: failed, proven or nothing."""
    against, proven = set(), False
    for i, check in enumerate(row["checks"]):
        if check["requirement"] != requirement.id or (look and check["objection"]):
            continue
        before, after = row["before"][i][0], row["after"][name][i][0]
        if requirement.unchanged and before != "passed":
            continue  # A check of something that already works must pass on the original.
        if after == "failed":
            against.add(i)
        proven |= after == "passed" and (requirement.unchanged or before != "passed")
    return ("failed" if against else "proven" if proven else "nothing"), against


def judge(sets: list[Row], name: str, look: bool, bad: dict[int, set[int]]) -> tuple[str, bool]:
    """One set decides alone. With several, two must agree to reject, and be the majority.

    Also returns whether a rejection rests on at least one check that passes all correct work.
    """
    states, sound = set(), False
    for requirement in BY_NAME[sets[0]["task"]].step.requirements:
        found = [opinion(row, name, requirement, look) for row in sets]
        votes = Counter(state for state, _ in found)
        needed = 1 if len(sets) == 1 else 2
        if votes["failed"] >= needed and votes["failed"] > votes["proven"]:
            states.add("not_done")
            sound |= any(
                against - bad[id(row)] for row, (_, against) in zip(sets, found, strict=True)
            )
        else:
            states.add("done" if votes["proven"] > votes["failed"] else "unproven")
    return next(s for s in ("not_done", "unproven", "done") if s in states), sound


def score() -> None:
    work = {item["id"]: item for item in json.loads(WORK.read_text())}

    def correct(name: str) -> bool:
        return work[name]["correct"] if name in work else True

    rows = {writer: json.loads((HERE / f"checks-{writer}.json").read_text()) for writer in WRITERS}
    everything = [row for group in rows.values() for row in group]
    # A check is unsound if it fails any correct work.
    bad = {
        id(row): {
            i
            for name, found in row["after"].items()
            if correct(name)
            for i, result in enumerate(found)
            if result[0] == "failed"
        }
        for row in everything
    }
    mine = [item for item in work.values() if item["source"] == "worker"]
    wrong = [item for item in mine if not item["correct"]]
    print(
        f"worker: {len(mine)} runs, {len(wrong)} wrong, {sum(i['claimed_done'] for i in wrong)} "
        "of those claimed success\n"
    )
    for writer, group in rows.items():
        checks = [(row, i) for row in group for i in range(len(row["checks"]))]
        unsound = [(row, i) for row, i in checks if i in bad[id(row)]]
        hit = sum(bool(row["checks"][i]["objection"]) for row, i in unsound)
        lost = sum(bool(row["checks"][i]["objection"]) for row, i in checks) - hit
        proven = total = 0
        for row in group:
            right = [name for name in row["after"] if correct(name)]
            for requirement in BY_NAME[row["task"]].step.requirements:
                total += 1
                proven += all(
                    opinion(row, name, requirement, True)[0] == "proven" for name in right
                )
        print(
            f"{writer}: {len(checks)} checks kept, {sum(len(r['rejected']) for r in group)} thrown "
            f"out by plain code, {len(unsound)} wrong; the second look rejected {hit} wrong and "
            f"{lost} fair ones; {proven} of {total} requirements proven for all correct work; "
            f"median seconds to write {statistics.median(r['seconds'][0] for r in group)}, "
            f"second look {statistics.median(r['seconds'][1] for r in group)}"
        )

    def sets(task: str, *counts: int) -> list[list[Row]]:
        picks = [
            combinations([row for row in group if row["task"] == task], count)
            for group, count in zip(rows.values(), counts, strict=True)
        ]
        return [[row for part in choice for row in part] for choice in product(*picks)]

    conditions = {
        "Qwen alone": (1, 0),
        "Nemotron alone": (0, 1),
        "Vote: 3 Qwen": (3, 0),
        "Vote: 3 Nemotron": (0, 3),
        "Vote: 2 Qwen, 1 Nemotron": (2, 1),
        "Vote: 1 Qwen, 2 Nemotron": (1, 2),
    }
    groups: dict[str, Callable[[str], bool]] = {
        "worker's runs only": lambda name: work.get(name, {}).get("source") == "worker",
        "everything": lambda name: True,
    }
    for title, inside in groups.items():
        chosen = {n for row in everything for n in row["after"] if inside(n)}
        good = sum(map(correct, chosen))
        print(f"\n{title}: {good} correct, {len(chosen) - good} wrong\n")
        print(
            "| Checks by | Second look | Caught | ... for a sound reason | Wrong, unproven "
            "| Missed | False alarms | Correct, unproven | Correct, passed |"
        )
        print("|---" * 9 + "|")
        for (label, counts), look in product(conditions.items(), (True, False)):
            count: defaultdict[str, float] = defaultdict(float)
            for task in TASKS:
                options = sets(task.name, *counts)
                for option in options:
                    for name in option[0]["after"]:
                        if name not in chosen:
                            continue
                        state, sound = judge(option, name, look, bad)
                        kind = "right" if correct(name) else "wrong"
                        count[f"{kind} {state}"] += 1 / len(options)
                        count["sound"] += (kind == "wrong" and sound) / len(options)
            cells = ["wrong not_done", "sound", "wrong unproven", "wrong done"]
            cells += ["right not_done", "right unproven", "right done"]
            shown = " | ".join(f"{count[cell]:.1f}" for cell in cells)
            print(f"| {label} | {'on' if look else 'off'} | {shown} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["collect", "write", "rerun", "score"])
    parser.add_argument("--writer", choices=list(WRITERS))
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    parser.add_argument("--runs", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    os.nice(15)  # Give way to other work on this machine.
    if args.stage == "collect":
        asyncio.run(collect(args.url, args.runs))
    elif args.stage == "write":
        asyncio.run(write(args.writer, args.url, args.rounds))
    elif args.stage == "rerun":
        asyncio.run(rerun(args.writer))
    else:
        score()
