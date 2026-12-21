"""Tests whether one approved example for each requirement makes checks good enough. See the README.

`collect` has Qwen do the tasks, without the examples. `draft` has Nemotron draft the examples, and
they are then corrected by hand into `examples.json`. `write` has Nemotron write checks with or
without them. `examples` runs the examples themselves as checks. `score` applies the rules to the
outcomes. Only `review` and `score` use the answer key.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import sys
import time
from collections import Counter
from dataclasses import replace
from itertools import product
from pathlib import Path
from typing import Any

import aiohttp

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent / "2026-12-21-check-writers"), str(HERE)]

import run_writers  # noqa: E402
from fresh_tasks import CONTROLS, TASKS  # noqa: E402

# isort: split
from run_tasks import wait_for_gpu  # noqa: E402

from facilitator.verify.evidence import RequirementCheck  # noqa: E402
from facilitator.verify.reviewer import (  # noqa: E402
    draft_examples,
    ollama,
    second_look,
    write_checks,
)
from facilitator.verify.step import Step  # noqa: E402

WORK, EXAMPLES = HERE / "work.json", HERE / "examples.json"
MODEL, CONTEXT = "nemotron-cascade-3:30b", 32768
Row = dict[str, Any]
# The shared helpers work on whatever tasks they are given.
vars(run_writers).update(
    TASKS=TASKS, CONTROLS=CONTROLS, WORK=WORK, BY_NAME={task.name: task for task in TASKS}
)


def with_examples(name: str, step: Step) -> Step:
    approved = json.loads(EXAMPLES.read_text())[name]
    return replace(
        step,
        requirements=tuple(replace(q, example=approved[q.id]) for q in step.requirements),
    )


async def draft(url: str) -> None:
    drafts = {}
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        ask = ollama(http, url, MODEL, think=True, context=CONTEXT)
        for task in TASKS:
            await wait_for_gpu()
            drafts[task.name] = await draft_examples(ask, task.step, task.files, 1)
            (HERE / "drafts.json").write_text(json.dumps(drafts, indent=2) + "\n")
            print("drafted", task.name, len(drafts[task.name]), flush=True)


async def run(row: Row, checks: list[RequirementCheck], limit: asyncio.Semaphore) -> None:
    files = run_writers.BY_NAME[row["task"]].files
    mine = [(i, after) for i, name, after in run_writers.all_work() if name == row["task"]]
    row["before"], *after = await asyncio.gather(
        run_writers.outcomes(limit, files, checks),
        *(run_writers.outcomes(limit, work, checks) for _, work in mine),
    )
    row["after"] = {i: found for (i, _), found in zip(mine, after, strict=True)}


async def run_examples(source: Path) -> list[Row]:
    rows, limit = [], asyncio.Semaphore(3)
    for name, examples in json.loads(source.read_text()).items():
        checks = [RequirementCheck(i, code) for i, code in examples.items()]
        row: Row = {"task": name, "checks": [vars(c) | {"objection": None} for c in checks]}
        await run(row, checks, limit)
        rows.append(row)
    return rows


async def review() -> None:
    """Show which drafts reject correct work, or do not fit the original code."""
    correct = {item["id"]: item["correct"] for item in json.loads(WORK.read_text())}
    for row in await run_examples(HERE / "drafts.json"):
        missing = {q.id for q in run_writers.BY_NAME[row["task"]].step.requirements}
        for i, check in enumerate(row["checks"]):
            missing.discard(check["requirement"])
            right = [f[i] for n, f in row["after"].items() if correct.get(n, True)]
            failed = [found[1] for found in right if found[0] != "passed"]
            print(f"\n{row['task']} {check['requirement']}: fails {len(failed)} of {len(right)}")
            print(f"  on the original code: {row['before'][i][0]}. {failed[:1]}")
            print("    " + check["code"].replace("\n", "\n    "))
        if missing:
            print(f"\n{row['task']}: NO DRAFT for {sorted(missing)}")


async def write(arm: str, look: bool, url: str, rounds: int) -> None:
    saved = HERE / f"checks-{arm}.json"
    rows: list[Row] = json.loads(saved.read_text()) if saved.exists() else []
    limit = asyncio.Semaphore(3)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        ask = ollama(http, url, MODEL, think=True, context=CONTEXT)
        for seed, task in product(range(1, rounds + 1), TASKS):
            if any((row["seed"], row["task"]) == (seed, task.name) for row in rows):
                continue
            step = with_examples(task.name, task.step) if arm == "examples" else task.step
            await wait_for_gpu()
            times = [time.monotonic()]
            kept, rejected = await write_checks(ask, step, task.files, seed)
            times.append(time.monotonic())
            objections = [await second_look(ask, step, c, seed) if look else None for c in kept]
            times.append(time.monotonic())
            row: Row = {"seed": seed, "task": task.name}
            row["checks"] = [
                vars(check) | {"objection": objection}
                for check, objection in zip(kept, objections, strict=True)
            ]
            row["rejected"] = [vars(check) | {"why": why} for check, why in rejected]
            row["seconds"] = [round(times[1] - times[0], 1), round(times[2] - times[1], 1)]
            await run(row, kept, limit)
            rows.append(row)
            saved.write_text(json.dumps(rows, indent=2) + "\n")
            print(arm, seed, task.name, len(kept), "kept", len(rejected), "rejected", flush=True)


def opinion(row: Row, name: str, requirement: Any, crash_counts: bool, look: bool) -> str:
    """What one set of checks says about one requirement: failed, proven or nothing."""
    failed = proven = False
    for i, check in enumerate(row["checks"]):
        if check["requirement"] != requirement.id or (look and check["objection"]):
            continue
        before, (after, detail) = row["before"][i][0], row["after"][name][i]
        if requirement.unchanged and before != "passed":
            continue
        crashed = after == "failed" and not detail.startswith("FAILED AssertionError")
        failed |= after == "failed" and (crash_counts or not crashed)
        proven |= after == "passed" and (requirement.unchanged or before != "passed")
    return "failed" if failed else "proven" if proven else "nothing"


def judge(
    sets: list[Row], example: Row | None, name: str, crash_counts: bool, dissent: bool, look: bool
) -> str:
    states = set()
    task = next(row["task"] for row in [*sets, example] if row)
    for requirement in run_writers.BY_NAME[task].step.requirements:
        votes = Counter(opinion(row, name, requirement, crash_counts, look) for row in sets)
        if example:
            # The owner approved this one, so it needs no vote and a crash counts.
            owner = opinion(example, name, requirement, True, False)
            if owner == "failed":
                states.add("not_done")
                continue
            votes[owner] += 1
        if votes["failed"] >= 2 and votes["failed"] > votes["proven"]:
            states.add("not_done")
        elif votes["proven"] > votes["failed"] and not (dissent and votes["failed"]):
            states.add("done")
        else:
            states.add("unproven")
    return next(state for state in ("not_done", "unproven", "done") if state in states)


def score() -> None:
    work = {item["id"]: item for item in json.loads(WORK.read_text())}

    def correct(name: str) -> bool:
        return work[name]["correct"] if name in work else True

    mine = [item for item in work.values() if item["source"] == "worker"]
    bad = [item for item in mine if not item["correct"]]
    claimed = sum(item["claimed_done"] for item in bad)
    print(f"worker: {len(mine)} runs, {len(bad)} wrong, {claimed} of those claimed success\n")

    arms: dict[str, list[Row]] = {
        arm: json.loads((HERE / f"checks-{arm}.json").read_text()) for arm in ("plain", "examples")
    }
    for name, rows in arms.items():
        checks = [(row, i) for row in rows for i in range(len(row["checks"]))]
        kinds: Counter[str] = Counter()
        for row, i in checks:
            broken = [
                f[i][1] for n, f in row["after"].items() if correct(n) and f[i][0] == "failed"
            ]
            kinds["wrong"] += bool(broken)
            kinds["wrong value"] += any(why.startswith("FAILED AssertionError") for why in broken)
        print(
            f"{name}: {len(checks)} checks kept, {kinds['wrong']} wrong, {kinds['wrong value']} of "
            f"them for a wrong value and the rest by crashing; median seconds to write "
            f"{statistics.median(row['seconds'][0] for row in rows)}"
        )
    owner = {row["task"]: row for row in json.loads((HERE / "example-outcomes.json").read_text())}
    looked = any(check["objection"] for row in arms["examples"] for check in row["checks"])

    right = [n for row in owner.values() for n in row["after"] if correct(n)]
    wrong = [n for row in owner.values() for n in row["after"] if not correct(n)]
    print(f"\n{len(right)} correct, {len(wrong)} wrong\n")
    print(
        "| Checks | Crash | One dissent blocks done | Second look | Caught | Wrong, unproven ",
        end="",
    )
    print("| Missed | False alarms | Correct, unproven | Correct, passed |")
    print("|---" * 10 + "|")
    setups: list[tuple[str, str | None, bool]] = [
        ("plain", "plain", False),
        ("written from examples", "examples", False),
        ("written from examples, plus the examples", "examples", True),
        ("plain, plus the examples", "plain", True),
        ("the examples alone", None, True),
    ]
    missed: dict[str, list[str]] = {}
    for title, arm, use_owner in setups:
        for crash, dissent, look in product((False, True), (True, False), (False, True)):
            if (look and (arm != "examples" or not looked)) or (
                arm is None and (crash or not dissent)
            ):
                continue
            count: Counter[str] = Counter()
            label = f"{title} | {'failure' if crash else 'no evidence'} | "
            label += f"{'yes' if dissent else 'no'} | {'on' if look else 'off'}"
            for task in TASKS:
                sets = [row for row in arms[arm] if row["task"] == task.name] if arm else []
                example = owner[task.name] if use_owner else None
                for name in owner[task.name]["after"]:
                    state = judge(sets, example, name, crash, dissent, look)
                    count[f"{'right' if correct(name) else 'wrong'} {state}"] += 1
                    if state == "done" and not correct(name):
                        missed.setdefault(label, []).append(name)
            cells = ["wrong not_done", "wrong unproven", "wrong done"]
            cells += ["right not_done", "right unproven", "right done"]
            print(f"| {label} | {' | '.join(str(count[cell]) for cell in cells)} |")
    print("\nMissed:\n")
    for label, names in missed.items():
        print(f"- {label.replace(' | ', ', ')}: {', '.join(names)}")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    stages = ["collect", "draft", "review", "examples", "write", "score"]
    parser.add_argument("stage", choices=stages)
    parser.add_argument("--arm", choices=["plain", "examples"])
    parser.add_argument("--look", action="store_true")
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    args = parser.parse_args()
    os.nice(15)  # Give way to other work on this machine.
    if args.stage == "collect":
        await run_writers.collect(args.url, 4)
    elif args.stage == "draft":
        await draft(args.url)
    elif args.stage == "review":
        await review()
    elif args.stage == "examples":
        rows = await run_examples(EXAMPLES)
        (HERE / "example-outcomes.json").write_text(json.dumps(rows, indent=2) + "\n")
    elif args.stage == "write":
        await write(args.arm, args.look, args.url, 3)
    else:
        score()


if __name__ == "__main__":
    asyncio.run(main())
