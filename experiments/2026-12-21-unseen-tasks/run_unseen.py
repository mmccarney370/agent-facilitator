"""Collects work on unseen tasks, then judges it under four rule sets. See the README.

`collect` runs the worker. `verify` writes the checks and runs them on the code before and after the
work. `controls` runs the same checks on more right answers. `score` applies the rule sets to the
saved outcomes. Only `score` uses the answer key.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
from collections import Counter
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import aiohttp
from controls import CONTROLS
from unseen import TASKS, Unseen

HERE = Path(__file__).parent
sys.path[:0] = [str(HERE.parent / f"2026-12-21-{name}") for name in ("local-model", "running-code")]

from run_conditions import run_one  # noqa: E402
from run_tasks import wait_for_gpu  # noqa: E402
from tasks import Task  # noqa: E402

from facilitator.verify.evidence import (  # noqa: E402
    CheckResult,
    RequirementCheck,
    run_requirement_checks,
)
from facilitator.verify.reviewer import ollama, second_look, write_checks  # noqa: E402
from facilitator.verify.verdict import decide  # noqa: E402

WORK, CHECKS = HERE / "work.json", HERE / "checks.json"
BY_NAME = {task.name: task for task in TASKS}
RULES = [("old", True), ("old", False), ("new", True), ("new", False)]


def save(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, indent=2) + "\n")


async def collect(model: str, url: str, runs: int) -> None:
    work: list[dict[str, Any]] = []
    for task in TASKS:
        for kind, files in [("right", task.right), *task.wrong.items()]:
            work.append(
                {"id": f"{task.name}-{kind}", "source": "written", "task": task.name}
                | {"correct": kind == "right", "claimed_done": True, "after": task.files | files}
            )
    for number in range(runs):
        for task in TASKS:
            await wait_for_gpu()
            job = Task(task.name, task.files, task.step.brief(), task.hidden_test)
            done = await run_one(job, "blocked", model, url, minutes=3)
            if "API Error" in json.dumps(done["transcript"]):
                raise SystemExit(f"the model never got the work: {done['transcript'][-1]}")
            shown = ("task", "passed", "claimed", "seconds", "stopped_by")
            print(json.dumps({key: done[key] for key in shown}), flush=True)
            work.append(
                {"id": f"{task.name}-{number}", "source": "worker", "task": task.name}
                | {"correct": done["passed"], "claimed_done": done["claimed"] == "yes"}
                | {"after": task.files | done["files"], "claimed": done["claimed"]}
                | {key: done[key] for key in ("seconds", "stopped_by", "test_output", "transcript")}
            )
            save(WORK, work)


async def verify(model: str, url: str, rounds: int) -> None:
    # The answer key is dropped here, and the written work is not marked as such.
    work = [(item["id"], item["task"], item["after"]) for item in json.loads(WORK.read_text())]
    limit = asyncio.Semaphore(3)
    rows: list[dict[str, Any]] = []

    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=300)) as http:
        ask = ollama(http, url, model)
        for seed in range(1, rounds + 1):
            for task in TASKS:
                await wait_for_gpu()
                times = [time.monotonic()]
                kept, rejected = await write_checks(ask, task.step, task.files, seed)
                times.append(time.monotonic())
                objections = [await second_look(ask, task.step, check, seed) for check in kept]
                times.append(time.monotonic())

                runs: list[float] = []

                async def outcomes(
                    files: dict[str, str], kept: Any = kept, runs: list[float] = runs
                ) -> list[Any]:
                    async with limit:
                        began = time.monotonic()
                        found = await run_requirement_checks(files, kept)
                        runs.append(round(time.monotonic() - began, 1))
                    return [[result.outcome, result.detail] for result in found]

                mine = [(i, after) for i, name, after in work if name == task.name]
                before, *after = await asyncio.gather(
                    outcomes(task.files), *(outcomes(files) for _, files in mine)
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
                        "seconds": {
                            "write": round(times[1] - times[0], 1),
                            "second_look": round(times[2] - times[1], 1),
                            "run_each": runs,
                        },
                        "before": before,
                        "after": {i: found for (i, _), found in zip(mine, after, strict=True)},
                    }
                )
                print(seed, task.name, len(kept), "checks", len(rejected), "rejected", flush=True)
                save(CHECKS, rows)


async def controls() -> None:
    """Run the saved checks on the clean controls. No model is involved."""
    rows = json.loads(CHECKS.read_text())
    limit = asyncio.Semaphore(3)

    async def run(row: dict[str, Any], files: dict[str, str]) -> list[Any]:
        checks = [RequirementCheck(c["requirement"], c["code"]) for c in row["checks"]]
        async with limit:
            found = await run_requirement_checks(BY_NAME[row["task"]].files | files, checks)
        return [[result.outcome, result.detail] for result in found]

    for row in rows:
        mine = CONTROLS[row["task"]]
        found = await asyncio.gather(*(run(row, files) for files in mine))
        row["after"] |= {f"{row['task']}-control{i}": one for i, one in enumerate(found)}
    save(CHECKS, rows)


def judge(
    task: Unseen, rules: str, before: Sequence[CheckResult], after: Sequence[CheckResult]
) -> tuple[str, set[int]]:
    """The verdict, and which checks spoke against the work."""
    unchanged = {item.id: item.unchanged for item in task.step.requirements}
    against = {i for i, result in enumerate(after) if result.outcome == "failed"}
    if rules == "new":
        verdict = decide(task.step.requirements, [], before, after, claimed_done=True)
        wrong = {i for i, r in enumerate(before) if unchanged[r.name] and r.outcome != "passed"}
        return verdict.state, against - wrong
    # As the verifier was before: one failure means not done, one pass means done.
    passed = any(result.outcome == "passed" for result in after)
    return "not_done" if against else "done" if passed else "unproven", against


def score() -> None:
    work = {item["id"]: item for item in json.loads(WORK.read_text())}
    rows = json.loads(CHECKS.read_text())
    rounds = len({row["seed"] for row in rows})
    group, correct = {}, {}
    for row in rows:
        for name in row["after"]:
            item = work.get(name, {"source": "control", "correct": True})
            correct[name] = item["correct"]
            # Our own right answers are controls too.
            known = item["source"] != "worker" and item["correct"]
            group[name] = "control" if known else item["source"]
    wrong_work = [item for item in work.values() if not item["correct"]]
    mine = [item for item in wrong_work if item["source"] == "worker"]
    print(f"worker: {len(mine)} wrong, {sum(i['claimed_done'] for i in mine)} of those claimed")

    for groups in (["worker"], ["written"], ["control"], ["worker", "written", "control"]):
        inside = [name for name in group if group[name] in groups]
        right = sum(correct[name] for name in inside)
        print(f"\n{' + '.join(groups)}: {right} correct, {len(inside) - right} wrong")
        print(
            "| Rules | Caught | ... for a sound reason | Wrong, flagged unproven | Missed "
            "| False alarms | Correct, flagged unproven | Correct, passed | Bad check sets |"
        )
        print("|---" * 9 + "|")
        for rules, look in RULES:
            count: Counter[str] = Counter()
            for row in rows:
                task = BY_NAME[row["task"]]
                use = [i for i, c in enumerate(row["checks"]) if not look or not c["objection"]]

                def results(found: Any, row: Any = row, use: Any = use) -> list[CheckResult]:
                    return [CheckResult(row["checks"][i]["requirement"], *found[i]) for i in use]

                before = results(row["before"])
                # A check is unsound if it fails any correct work.
                unsound = {
                    i
                    for name, found in row["after"].items()
                    if correct[name]
                    for i, result in enumerate(results(found))
                    if result.outcome == "failed"
                }
                rejected = 0
                for name, found in row["after"].items():
                    if name not in inside:
                        continue
                    state, against = judge(task, rules, before, results(found))
                    kind = "right" if correct[name] else "wrong"
                    count[f"{kind} {state}"] += 1
                    count["caught soundly"] += kind == "wrong" and bool(against - unsound)
                    rejected += kind == "right" and state == "not_done"
                count["bad sets"] += rejected > 0
            cells = ["wrong not_done", "caught soundly", "wrong unproven", "wrong done"]
            cells += ["right not_done", "right unproven", "right done"]
            name = f"{rules} rules, second look {'on' if look else 'off'}"
            shown = " | ".join(f"{count[cell] / rounds:.1f}" for cell in cells)
            print(f"| {name} | {shown} | {count['bad sets']} of {len(rows)} |")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["collect", "verify", "controls", "score"])
    parser.add_argument("--model", default="qwen3.5:9b")
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    parser.add_argument("--runs", type=int, default=4)
    parser.add_argument("--rounds", type=int, default=3)
    args = parser.parse_args()
    os.nice(15)  # Give way to other work on this machine.
    if args.stage == "collect":
        asyncio.run(collect(args.model, args.url, args.runs))
    elif args.stage == "verify":
        asyncio.run(verify(args.model, args.url, args.rounds))
    elif args.stage == "controls":
        asyncio.run(controls())
    else:
        score()
