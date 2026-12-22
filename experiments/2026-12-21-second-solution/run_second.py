"""Tests whether second solutions find the wrong work that no check catches. See the README.

`collect`, `draft`, `review`, `examples` and `write` prepare the work and the checks, as in the
approved examples experiment. `second` has Nemotron write second solutions and trials. `compare`
runs them. `score` applies the rules. Only `review`, `compare` and `score` use the answer key.

`--smoke` runs `second`, `compare` and `score` on the work of the approved examples experiment. That
is to find faults in this code and counts for nothing.
"""

from __future__ import annotations

import argparse
import ast
import asyncio
import json
import os
import statistics
import sys
import time
from collections import Counter
from itertools import product
from pathlib import Path
from typing import Any

import aiohttp

HERE = Path(__file__).parent
FIRST = HERE.parent / "2026-12-21-examples"
sys.path[:0] = [str(FIRST), str(HERE)]

import run_examples as first  # noqa: E402
import run_writers  # noqa: E402
import sixteen_tasks  # noqa: E402
from run_tasks import wait_for_gpu  # noqa: E402
from unseen import Unseen  # noqa: E402

from facilitator.verify import trials as t  # noqa: E402
from facilitator.verify.evidence import RequirementCheck  # noqa: E402
from facilitator.verify.reviewer import ollama  # noqa: E402
from facilitator.verify.second import (  # noqa: E402
    meets_examples,
    with_opinion,
    write_solution,
    write_trial,
)
from facilitator.verify.verdict import State, Verdict  # noqa: E402

Row = dict[str, Any]
ROUNDS = 3
PARALLEL = 3
smoke = False


def use_new_tasks() -> None:
    new = sixteen_tasks.TASKS
    mine = {"TASKS": new, "WORK": HERE / "work.json"}
    vars(first).update(mine, HERE=HERE, EXAMPLES=HERE / "examples.json")
    vars(run_writers).update(
        mine, CONTROLS=sixteen_tasks.CONTROLS, BY_NAME={task.name: task for task in new}
    )


def tasks() -> list[Unseen]:
    found: list[Unseen] = vars(first)["TASKS"]
    return found


def path(name: str) -> Path:
    return HERE / f"{'smoke-' if smoke else ''}{name}.json"


def save(name: str, rows: list[Row]) -> None:
    path(name).write_text(json.dumps(rows, indent=2) + "\n")


def load(name: str) -> list[Row]:
    return json.loads(path(name).read_text()) if path(name).exists() else []


def kept(ask: Any, replies: list[Any]) -> Any:
    """`ask`, with every reply put aside, so that a rejected one can be read."""

    async def also(prompt: str, schema: Any, seed: int) -> Any:
        replies.append(None)
        replies[-1] = await ask(prompt, schema, seed)
        return replies[-1]

    return also


def broken(reply: Any) -> bool:
    """Whether any code in a reply cannot be read as it came."""
    codes = [item["code"] for item in reply["files"]] if "files" in reply else [reply["code"]]
    try:
        for code in codes:
            ast.parse(code)
    except (SyntaxError, ValueError):
        return True
    return False


async def second(url: str) -> None:
    rows = load("second")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        ask = ollama(http, url, first.MODEL, think=True, context=first.CONTEXT)
        for seed, task in product(range(1, ROUNDS + 1), tasks()):
            if any((row["seed"], row["task"]) == (seed, task.name) for row in rows):
                continue
            step = first.with_examples(task.name, task.step)
            await wait_for_gpu()
            start = time.monotonic()
            replies: list[Any] = []
            solution = await write_solution(kept(ask, replies), step, task.files, seed, again=False)
            between = time.monotonic()
            trial = await write_trial(kept(ask, replies), step, task.files, seed, again=False)
            seconds = [round(between - start, 1), round(time.monotonic() - between, 1)]
            rows.append({"seed": seed, "task": task.name, "solution": solution, "trial": trial})
            rows[-1]["seconds"] = seconds
            rows[-1]["repaired"] = [
                bool(used) and broken(reply)
                for reply, used in zip(replies, (solution, trial), strict=True)
            ]
            if not (solution and trial):
                rows[-1]["rejected"] = [
                    reply
                    for reply, used in zip(replies, (solution, trial), strict=True)
                    if not used
                ]
            save("second", rows)
            state = f"solution {'yes' if solution else 'NO'}, trial {'yes' if trial else 'NO'}"
            print("second", seed, task.name, state, *seconds, flush=True)


def agreed(rights: list[t.Runs], trial: int, seed: int) -> str | None:
    """What all of our right answers give, or None if they differ or one gives nothing."""
    cells = [run.cells[trial][seed] for run in rights]
    same = len({cell.text for cell in cells}) == 1 and all(cell.how == "ok" for cell in cells)
    return cells[0].text if same else None


def differs(cell: t.Cell, truth: str) -> bool:
    return cell.how not in ("late", "not run") and (cell.how != "ok" or cell.text != truth)


def group(case: t.Case, rights: list[t.Runs], correct: bool) -> str:
    """What a flagged case shows. The names are in the order in which a piece takes them."""
    truth = agreed(rights, case.trial, case.seed)
    if truth is None:
        return "4 the brief is silent"
    if case.kind != "result" or case.work != truth:
        return "1 the answer key missed a fault" if correct else "1 a real fault"
    return "3 the second solutions share a mistake" if correct else "2 a wrong reason"


async def compare() -> None:
    rows, written = load("opinions"), load("second")
    correct = {item["id"]: item["correct"] for item in json.loads(first.WORK.read_text())}
    approved = json.loads(first.EXAMPLES.read_text())
    gate = asyncio.Semaphore(PARALLEL)

    for task in tasks():
        mine = [row for row in written if row["task"] == task.name]
        if len(mine) < ROUNDS or any(row["task"] == task.name for row in rows):
            continue
        start = time.monotonic()
        step = first.with_examples(task.name, task.step)
        examples = [RequirementCheck(i, code) for i, code in approved[task.name].items()]
        solutions = [row["solution"] for row in mine]
        trials = [row["trial"] for row in mine if row["trial"]]
        usable = [bool(files) and await meets_examples(files, examples) for files in solutions]
        codes = [
            code
            for files, ok in zip(solutions, usable, strict=True)
            if ok
            for name, code in files.items()
            if name.endswith(".py")
        ]
        numbers = t.numbers_in(step.brief(), codes)

        async def run(
            files: Any, trials: Any = trials, numbers: Any = numbers, solutions: Any = solutions
        ) -> t.Runs:
            async with gate:
                return await t.run_trials(files, trials, numbers, calls=files in solutions)

        right_files = [
            task.files | files for files in (task.right, *vars(run_writers)["CONTROLS"][task.name])
        ]
        found = await asyncio.gather(*map(run, [*right_files, *filter(None, solutions)]))
        rights, rest = found[: len(right_files)], iter(found[len(right_files) :])
        every = [next(rest) if files else None for files in solutions]
        good = [runs for runs, ok in zip(every, usable, strict=True) if ok and runs]

        cells = list(product(range(len(trials)), range(t.SEEDS)))
        truths = {cell: text for cell in cells if (text := agreed(rights, *cell)) is not None}
        row: Row = {"task": task.name, "trials": len(trials), "usable": usable}
        row["cases"], row["known"] = len(cells), len(truths)
        # A second solution is wrong if it differs where all of our right answers agree.
        row["wrong"] = [
            runs is None or any(differs(runs.cells[a][b], text) for (a, b), text in truths.items())
            for runs in every
        ]

        async def judge(
            name: str, files: Any, trials: Any = trials, numbers: Any = numbers,
            good: Any = good, rights: Any = rights, truths: Any = truths,
        ) -> tuple[str, Row]:  # fmt: skip
            async with gate:
                opinion, work = await t.judge(files, trials, numbers, good, cover=True)
            shows = [(a, b) for (a, b), text in truths.items() if differs(work.cells[a][b], text)]
            groups = Counter(group(case, rights, correct.get(name, True)) for case in opinion.cases)
            return name, {
                "state": opinion.state, "why": opinion.why, "late": opinion.late,
                "solutions": opinion.solutions, "total": opinion.total, "agreed": opinion.agreed,
                "compared": opinion.compared, "differ": len(opinion.cases),
                "any_one": len(opinion.any_one), "groups": dict(sorted(groups.items())),
                "kinds": dict(Counter(case.kind for case in opinion.cases)),
                "not_run": sum(cell.how == "not run" for part in work.cells for cell in part),
                # On how many cases the work is wrong, by our right answers.
                "shows": len(shows), "branches": t.branches(files, work),
                "shortest": [vars(case) for case in opinion.cases[:3]],
            }  # fmt: skip

        pieces = [(name, files) for name, of, files in run_writers.all_work() if of == task.name]
        row["work"] = dict(await asyncio.gather(*(judge(*piece) for piece in pieces)))
        row["seconds"] = round(time.monotonic() - start)
        rows.append(row)
        save("opinions", rows)
        states = Counter(item["state"] for item in row["work"].values())
        print("compared", task.name, dict(states), row["seconds"], "seconds", flush=True)


def held_back(state: str, item: Row, rule: str) -> State:
    """The verdict after the second solutions had their say."""
    verdict = Verdict(state, (), false_claim=False)  # type: ignore[arg-type]
    if rule == "checks alone":
        return verdict.state
    if rule == "any one differs":
        return (
            "unproven" if state == "done" and (item["any_one"] or item["late"]) else verdict.state
        )
    case = t.Case(0, 0, (), "", "")
    opinion = t.Opinion(
        item["solutions"], item["total"], item["agreed"], item["compared"],
        (case,) * bool(item["differ"]), late=item["late"],
    )  # fmt: skip
    assert opinion.state == item["state"]
    return with_opinion(verdict, opinion, strict=rule == "strict").state


def why_rejected(reply: Any, kind: str) -> str:
    """Why a reply could not be used, for the report."""
    if reply is None:
        return "no answer"
    codes = [item["code"] for item in reply["files"]] if "files" in reply else [reply["code"]]
    for code in codes:
        try:
            ast.parse(code)
        except (SyntaxError, ValueError) as error:
            return f"cannot be read: {error}"
    return "no `trial` function" if kind == "trial" else "none of the files that the task names"


def score() -> None:
    folder = FIRST if smoke else HERE
    checks: list[Row] = json.loads((folder / "checks-examples.json").read_text())
    outcomes = json.loads((folder / "example-outcomes.json").read_text())
    owner = {row["task"]: row for row in outcomes}
    items = {item["id"]: item for item in json.loads(first.WORK.read_text())}
    opinions, written = load("opinions"), load("second")

    pieces: list[Row] = []
    for row in opinions:
        sets = [one for one in checks if one["task"] == row["task"]]
        for name, item in row["work"].items():
            state = first.judge(sets, owner[row["task"]], name, False, True, False)
            known = items.get(name, {"correct": True, "source": "written"})
            needed = run_writers.BY_NAME[row["task"]].step.requirements
            thin = any(
                sum(first.opinion(one, name, need, False, False) != "nothing" for one in sets) < 2
                for need in needed
            )
            nothing = item["solutions"] < 2 or not row["trials"]
            extra = {"name": name, "checks": state, "thin": thin, "nothing": nothing}
            pieces.append(item | extra | {
                key: known[key] for key in ("correct", "source")
            })  # fmt: skip
    right = [piece for piece in pieces if piece["correct"]]
    wrong = [piece for piece in pieces if not piece["correct"]]
    print(f"{len(opinions)} tasks, {len(right)} correct and {len(wrong)} wrong pieces\n")

    print("| Rule | Caught | Wrong, unproven | Missed | Rejected | Correct, unproven | Passed |")
    print("|---" * 7 + "|")
    rules = {
        "checks alone": "Checks alone",
        "two agree": "**Two agree (the main rule)**",
        "against": "Two agree, and a task without usable replies counts against it",
        "strict": 'Two agree, and no second opinion is "unproven"',
        "any one differs": "Any one differs (cannot win)",
        "two groups": "Two agree, and usable checks from two groups (cannot win)",
    }
    missed: dict[str, list[str]] = {}
    for rule, title in rules.items():
        cells = []
        for part in (wrong, right):
            if rule == "two groups":
                states = [held_back(piece["checks"], piece, "two agree") for piece in part]
                states = [
                    "unproven" if state == "done" and piece["thin"] else state
                    for piece, state in zip(part, states, strict=True)
                ]
            elif rule == "against":
                # Its wrong pieces keep the verdict of the checks. Its correct ones are held back.
                states = [
                    "unproven"
                    if piece["nothing"] and piece["correct"] and piece["checks"] == "done"
                    else held_back(piece["checks"], piece, "two agree")
                    for piece in part
                ]
            else:
                states = [held_back(piece["checks"], piece, rule) for piece in part]
            cells += [states.count(state) for state in ("not_done", "unproven", "done")]
            if part is wrong:
                missed[rule] = [
                    f"{piece['name']} ({piece['source']})"
                    for piece, state in zip(part, states, strict=True)
                    if state == "done"
                ]
        print(f"| {title} | {' | '.join(map(str, cells))} |")
        if rule == "two agree":
            main = cells
        if rule == "against":
            against = cells
    for rule, names in missed.items():
        print(f"\nMissed, {rule}: {', '.join(names) or 'none'}")

    before, after = len(missed["checks alone"]), len(missed["two agree"])
    caught, _, done, rejected, _, passed = main
    bars = []
    for counted in (main, against):
        caught, _, done, rejected, _, passed = counted
        bar = done * 20 <= len(wrong) and caught * 2 >= len(wrong)
        bars.append(bar and rejected * 10 <= len(right) and passed * 2 >= len(right))
    print(f"\nThe bar, main rule: {'met' if bars[0] else 'MISSED'}")
    print(f"The bar, with unusable tasks counted against it: {'met' if bars[1] else 'MISSED'}")
    print(f"The bar: {'met' if all(bars) else 'MISSED'}")
    caught, _, done, rejected, _, passed = main
    step = before - after >= 2 and after * 2 <= before and passed * 2 >= len(right)
    result = "inconclusive" if before < 2 else "yes" if step else "NO"
    print(f"A step forward: {result} ({before} misses before, {after} after)")
    held = [
        p for p in right if p["checks"] == "done" and held_back("done", p, "two agree") != "done"
    ]
    if before >= 2:
        real = [p for p in wrong if p["checks"] == "done" and "1 a real fault" in p["groups"]]
        failed = len(real) * 2 < before or len(held) * 3 > len(right)
        print(f"The method: {'FAILS' if failed else 'holds'} ({len(real)} of {before} for a fault)")

    for at, kind in enumerate(("solution", "trial")):
        repaired = [row["repaired"][at] for row in written if "repaired" in row]
        print(
            f"\nReplies, {kind}: {len(written)}, rejected {sum(not r[kind] for r in written)}, "
            f"repaired {sum(repaired) if repaired else 'not recorded'}"
        )

    for row in written:
        lost = [kind for kind in ("solution", "trial") if not row[kind]]
        for kind, reply in zip(lost, row.get("rejected", []), strict=True):
            print(f"- rejected {kind}, {row['task']} {row['seed']}: {why_rejected(reply, kind)}")
    unusable = [r["task"] for r in opinions if sum(r["usable"]) < 2 or not r["trials"]]
    print(f"Tasks where the method had nothing to say: {unusable or 'none'}")

    print("\nFlagged pieces by what they show, whatever the checks said:")
    for label, part in (("wrong", wrong), ("correct", right)):
        groups = Counter(min(piece["groups"]) for piece in part if piece["groups"])
        print(f"- {label}: {dict(sorted(groups.items()))}")
    key = [p["name"] for p in right if "1 the answer key missed a fault" in p["groups"]]
    print(f"- to read by hand, called correct but unlike all our right answers: {key or 'none'}")
    left = [p for p in wrong if p["checks"] == "done" and not p["differ"]]
    print(
        "- missed by both:", [(p["name"], f"shown by {p['shows']} cases") for p in left] or "none"
    )
    print("- unsteady:", [p["name"] for p in pieces if p["kinds"].get("unstable")] or "none")

    print("\nThe wrong pieces, by source and by how many cases show the fault:")
    for source in ("written", "worker"):
        part = [piece for piece in wrong if piece["source"] == source]
        hard = [piece for piece in part if piece["shows"] * 4 < piece["total"]]
        never = [piece["name"] for piece in part if not piece["shows"]]
        for label, some in (("all", part), ("under 1 in 4 cases", hard)):
            print(f"- {source}, {label}: {sum(bool(p['differ']) for p in some)} of {len(some)}")
        print(f"- {source}, never reached: {never or 'none'}")

    count = [
        (bool(one["solution"]), ok, bad)
        for row in opinions
        for one, ok, bad in zip(
            [w for w in written if w["task"] == row["task"]],
            row["usable"], row["wrong"], strict=True,
        )
    ]  # fmt: skip
    print("\nPredictions:")
    print(
        f"2. second solutions wrong: {sum(b for *_, b in count)} of {len(count)} in all,", end=" "
    )
    print(f"{sum(b for _, ok, b in count if ok)} of {sum(ok for _, ok, _ in count)} usable ones")
    passing = [piece for piece in right if piece["checks"] == "done"]
    for rule in ("two agree", "strict", "any one differs"):
        cost = sum(held_back("done", piece, rule) != "done" for piece in passing)
        print(f"3. correct work held back, {rule}: {cost} of {len(passing)}")
    few = [row["task"] for row in opinions if sum(row["usable"]) < 2]
    none = Counter(piece["why"].split(":")[0] for piece in pieces if piece["why"])
    print(f"5. fewer than two usable: {few or 'none'}; pieces with no opinion: {dict(none)}")
    shares = [a / b for piece in pieces for a, b in [piece["branches"]] if b]
    print(f"6. branches reached, middle piece: {statistics.median(shares):.0%}")
    silent = [piece for piece in held if min(piece["groups"], default="").startswith("4")]
    print(f"7. of the {len(held)} held back, only where the brief is silent: {len(silent)}")
    not_run = sum(piece["not_run"] for piece in pieces)
    print(f"Cases not run for lack of time: {not_run}")


async def main() -> None:
    global smoke
    parser = argparse.ArgumentParser(description=__doc__)
    shared = ["collect", "draft", "review", "examples", "write"]
    parser.add_argument("stage", choices=[*shared, "second", "compare", "score"])
    parser.add_argument("--smoke", action="store_true")
    parser.add_argument("--url", default="http://127.0.0.1:11435")
    args = parser.parse_args()
    smoke = args.smoke
    if smoke and args.stage in shared:
        parser.error("--smoke uses the work and checks that exist")
    if not smoke:
        use_new_tasks()
    os.nice(15)  # Give way to other work on this machine.
    if args.stage == "second":
        await second(args.url)
    elif args.stage == "compare":
        await compare()
    elif args.stage == "score":
        score()
    else:
        arm = ["--arm", "examples"] if args.stage == "write" else []
        sys.argv = [sys.argv[0], args.stage, *arm, "--url", args.url]
        await first.main()


if __name__ == "__main__":
    asyncio.run(main())
