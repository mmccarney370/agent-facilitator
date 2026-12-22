"""Every case that held back correct work where the brief is silent, to count the questions.

    python questions.py        # runs the same trials again on those pieces only

Changes no verdict. The cases are written to questions.json, and grouped by hand in the README.
"""

import asyncio
import json
import sys
from typing import Any

import extra_rows
import run_second as r

t: Any = vars(r)["t"]
first: Any = vars(r)["first"]
writers: Any = vars(r)["run_writers"]


async def main() -> None:
    held = [
        piece
        for piece in extra_rows.pieces()
        if piece["correct"] and piece["differ"] and piece["before"] == "done"
    ]
    work = {name: (of, files) for name, of, files in writers.all_work()}
    approved = json.loads(first.EXAMPLES.read_text())
    opinions = {row["task"]: row for row in r.load("opinions")}
    gate = asyncio.Semaphore(r.PARALLEL)
    only = set(sys.argv[1:])
    found: dict[str, dict[str, list[str]]] = {}
    for task in r.tasks():
        pieces = [piece for piece in held if piece["task"] == task.name]
        if not pieces or (only and task.name not in only):
            continue
        mine = [row for row in r.load("second") if row["task"] == task.name]
        usable = opinions[task.name]["usable"]
        solutions = [row["solution"] for row, ok in zip(mine, usable, strict=True) if ok]
        trials = [row["trial"] for row in mine if row["trial"]]
        step = first.with_examples(task.name, task.step)
        assert set(approved[task.name]) == {one.id for one in step.requirements}
        codes = [
            code for files in solutions for name, code in files.items() if name.endswith(".py")
        ]
        numbers = t.numbers_in(step.brief(), codes)

        async def run(files: Any, calls: bool, trials: Any = trials, numbers: Any = numbers) -> Any:
            async with gate:
                return await t.run_trials(files, trials, numbers, calls=calls)

        controls = vars(writers)["CONTROLS"][task.name]
        rights_files = [task.files | files for files in (task.right, *controls)]
        runs = await asyncio.gather(
            *(run(files, True) for files in solutions), *(run(f, False) for f in rights_files)
        )
        good, rights = runs[: len(solutions)], runs[len(solutions) :]
        for piece in pieces:
            opinion, _ = await t.judge(work[piece["name"]][1], trials, numbers, good)
            distinct: dict[str, list[str]] = {}
            for case in opinion.cases:
                if r.group(case, rights, True).startswith("4"):
                    distinct[" ; ".join(case.calls)] = [case.work, case.others]
            same = len(opinion.cases) == piece["differ"]
            print(piece["name"], len(opinion.cases), "cases,", len(distinct), "different,", same)
            found[piece["name"]] = distinct
    name = "questions" + "".join(f"-{one}" for one in sorted(only)) + ".json"
    (r.HERE / name).write_text(json.dumps(found, indent=1) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
