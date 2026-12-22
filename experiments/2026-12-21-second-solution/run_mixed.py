"""Compares three solutions by one model with three by different ones. See the README.

`write` has Gemma and Qwen write solutions for the same tasks. `compare` runs them on the very same
cases as the main run, which must be finished. `score` applies the rule. It changes nothing in the
main run. `--smoke` uses the work of the approved examples experiment, and counts for nothing.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from collections import Counter
from itertools import combinations, product
from typing import Any

import aiohttp
import run_second as main_run  # Also says where the others are.

# isort: split
import run_examples as first
import run_writers
from run_tasks import wait_for_gpu

from facilitator.verify import trials as t
from facilitator.verify.evidence import RequirementCheck
from facilitator.verify.reviewer import ollama
from facilitator.verify.second import meets_examples, write_solution

Row = dict[str, Any]
MODELS = {"gemma": "gemma4:12b", "qwen": "qwen3.5:9b"}
ROUNDS = main_run.ROUNDS
TRIOS = {
    **{name: [(name, seed) for seed in range(1, ROUNDS + 1)] for name in ("nemotron", *MODELS)},
    "mixed": [(name, 1) for name in ("nemotron", *MODELS)],
}


async def write(url: str) -> None:
    rows = main_run.load("mixed-solutions")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        # One model at a time, because loading one takes long.
        for name, seed, task in product(MODELS, range(1, ROUNDS + 1), main_run.tasks()):
            if any((r["model"], r["seed"], r["task"]) == (name, seed, task.name) for r in rows):
                continue
            ask = ollama(http, url, MODELS[name], think=True, context=first.CONTEXT)
            step = first.with_examples(task.name, task.step)
            await wait_for_gpu()
            start = time.monotonic()
            solution = await write_solution(ask, step, task.files, seed, again=False)
            rows.append({"model": name, "seed": seed, "task": task.name, "solution": solution})
            rows[-1]["seconds"] = round(time.monotonic() - start, 1)
            main_run.save("mixed-solutions", rows)
            print(name, seed, task.name, "yes" if solution else "NO", flush=True)


def shared(trio: list[t.Runs], truths: dict[tuple[int, int], str]) -> int:
    """On how many cases two of them give the same wrong result."""
    return sum(
        any(
            a.cells[i][seed].how == b.cells[i][seed].how == "ok"
            and a.cells[i][seed].text == b.cells[i][seed].text != truth
            for a, b in combinations(trio, 2)
        )
        for (i, seed), truth in truths.items()
    )


async def compare() -> None:
    rows = main_run.load("mixed-opinions")
    written: list[Row] = [row | {"model": "nemotron"} for row in main_run.load("second")]
    written += main_run.load("mixed-solutions")
    approved = json.loads(first.EXAMPLES.read_text())
    gate = asyncio.Semaphore(main_run.PARALLEL)
    for task in main_run.tasks():
        mine = {(r["model"], r["seed"]): r for r in written if r["task"] == task.name}
        if len(mine) < ROUNDS * 3 or any(row["task"] == task.name for row in rows):
            continue
        start = time.monotonic()
        step = first.with_examples(task.name, task.step)
        examples = [RequirementCheck(i, code) for i, code in approved[task.name].items()]
        solutions = {key: row["solution"] for key, row in mine.items() if row["solution"]}
        usable = [key for key, files in solutions.items() if await meets_examples(files, examples)]
        # As in the main run, so that every trio sees the very same cases.
        trials = [mine["nemotron", s]["trial"] for s in range(1, ROUNDS + 1)]
        trials = [trial for trial in trials if trial]
        codes = [
            code
            for key in usable
            if key[0] == "nemotron"
            for name, code in solutions[key].items()
            if name.endswith(".py")
        ]
        numbers = t.numbers_in(step.brief(), codes)

        async def run(
            files: Any, trials: Any = trials, numbers: Any = numbers, calls: bool = True
        ) -> t.Runs:
            async with gate:
                return await t.run_trials(files, trials, numbers, calls=calls)

        controls = vars(run_writers)["CONTROLS"][task.name]
        rights = await asyncio.gather(
            *(run(task.files | files, calls=False) for files in (task.right, *controls))
        )
        runs = dict(
            zip(solutions, await asyncio.gather(*map(run, solutions.values())), strict=True)
        )
        cells = product(range(len(trials)), range(t.SEEDS))
        truths = {c: text for c in cells if (text := main_run.agreed(rights, *c)) is not None}
        right_alone = {
            key: not any(main_run.differs(one.cells[a][b], text) for (a, b), text in truths.items())
            for key, one in runs.items()
        }
        row: Row = {"task": task.name, "known": len(truths), "trios": {}}
        row["alone"] = {
            f"{name}-{seed}": {
                "usable": (name, seed) in usable, "right": right_alone.get((name, seed), False)
            }
            for name, seed in mine
        }  # fmt: skip

        async def judge(
            name: str, files: Any, good: Any, ran: Any, trials: Any = trials, numbers: Any = numbers
        ) -> tuple[str, Row]:
            async with gate:
                opinion, _ = await t.judge(files, trials, numbers, good, work=ran)
            return name, {
                "solutions": opinion.solutions, "total": opinion.total, "agreed": opinion.agreed,
                "compared": opinion.compared, "differ": len(opinion.cases), "late": opinion.late,
                "state": opinion.state, "any_one": len(opinion.any_one),
            }  # fmt: skip

        pieces = [(name, files) for name, of, files in run_writers.all_work() if of == task.name]
        # The same for every trio, so once is enough.
        ran = await asyncio.gather(*(run(files, calls=False) for _, files in pieces))
        for trio, members in TRIOS.items():
            good = [runs[key] for key in members if key in usable]
            found = {"usable": len(good), "shared": shared(good, truths)}
            work = dict(
                await asyncio.gather(
                    *(judge(*piece, good, one) for piece, one in zip(pieces, ran, strict=True))
                )
            )
            row["trios"][trio] = found | {"work": work}
        row["seconds"] = round(time.monotonic() - start)
        rows.append(row)
        main_run.save("mixed-opinions", rows)
        print("compared", task.name, {k: v["shared"] for k, v in row["trios"].items()}, flush=True)


def score() -> None:
    rows = main_run.load("mixed-opinions")
    folder = main_run.FIRST if main_run.smoke else main_run.HERE
    checks = json.loads((folder / "checks-examples.json").read_text())
    outcomes = json.loads((folder / "example-outcomes.json").read_text())
    owner = {row["task"]: row for row in outcomes}
    items = {item["id"]: item for item in json.loads(first.WORK.read_text())}
    print(f"{len(rows)} tasks\n")
    print("| Solutions by | Tasks with a shared mistake | Found | Of those, Qwen's own | ", end="")
    print("Correct held back | Fewer than two usable |\n|---|---|---|---|---|---|")
    result = {}
    for trio in TRIOS:
        count: Counter[str] = Counter()
        for row in rows:
            one = row["trios"][trio]
            count["shared"] += bool(one["shared"])
            count["few"] += one["usable"] < 2
            sets = [found for found in checks if found["task"] == row["task"]]
            for name, item in one["work"].items():
                state = first.judge(sets, owner[row["task"]], name, False, True, False)
                if state != "done":
                    continue
                known = items.get(name, {"correct": True, "source": "written"})
                kind = "right" if known["correct"] else "wrong"
                count[kind] += 1
                if main_run.held_back(state, item, "two agree") != "done":
                    count[f"{kind} held"] += 1
                    count["own"] += kind == "wrong" and known["source"] == "worker"
        print(f"| {trio} | {count['shared']} of {len(rows)} | ", end="")
        print(f"{count['wrong held']} of {count['wrong']} | {count['own']} | ", end="")
        print(f"{count['right held']} of {count['right']} | {count['few']} |")
        result[trio] = count
    print("\nAlone:")
    for model in ("nemotron", *MODELS):
        every = [v for row in rows for k, v in row["alone"].items() if k.startswith(f"{model}-")]
        good = [one for one in every if one["usable"]]
        print(
            f"- {model}: {len(good)} of {len(every)} usable, "
            f"{sum(one['right'] for one in good)} of those right on every case"
        )
    one, mixed = result["nemotron"], result["mixed"]
    if one["shared"] < 2:
        print("\nThe rule: inconclusive, because Nemotron hardly shares mistakes")
        return
    better = one["shared"] - mixed["shared"] >= 2 and mixed["shared"] * 2 <= one["shared"]
    better &= mixed["wrong held"] >= one["wrong held"]
    better &= mixed["right held"] <= one["right held"]
    print("\nThe rule:", "mixed is better here, repeat it" if better else "keep three by Nemotron")


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["write", "compare", "score"])
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    args = parser.parse_args()
    main_run.smoke = args.smoke
    if not args.smoke:
        main_run.use_new_tasks()
    os.nice(15)  # Give way to other work on this machine.
    if args.stage == "write":
        await write(args.url)
    elif args.stage == "compare":
        await compare()
    else:
        score()


if __name__ == "__main__":
    asyncio.run(main())
