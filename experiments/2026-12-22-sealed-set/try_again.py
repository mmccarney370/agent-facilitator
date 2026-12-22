"""Asks once more for the replies that the last run rejected. Not a score.

python try_again.py ask       # needs the local model
python try_again.py report    # needs the sandbox image
"""

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

import aiohttp

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "2026-12-21-second-solution"))

import run_second as r  # noqa: E402

from facilitator.verify import trials as t  # noqa: E402
from facilitator.verify.reviewer import ollama  # noqa: E402
from facilitator.verify.second import AGAIN, write_solution, write_trial  # noqa: E402

first: Any = vars(r)["first"]
SAVED = HERE / "retried.json"


async def ask_again(url: str) -> None:
    rows = json.loads(SAVED.read_text()) if SAVED.exists() else []
    by_name = {task.name: task for task in r.tasks()}
    lost = [
        (row, kind) for row in r.load("second") for kind in ("solution", "trial") if not row[kind]
    ]
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=1800)) as http:
        ask = ollama(http, url, first.MODEL, think=True, context=first.CONTEXT)
        for row, kind in lost:
            key = {"task": row["task"], "seed": row["seed"], "kind": kind}
            if any(key.items() <= one.items() for one in rows):
                continue
            task = by_name[row["task"]]
            step = first.with_examples(task.name, task.step)
            await vars(r)["wait_for_gpu"]()
            start, replies = time.monotonic(), list[Any]()
            write: Any = write_solution if kind == "solution" else write_trial
            # The first reply was rejected already, so this is exactly what asking again gives.
            seed = row["seed"] + AGAIN
            found = await write(r.kept(ask, replies), step, task.files, seed, again=False)
            seconds = round(time.monotonic() - start)
            rows.append(key | {"usable": found, "reply": replies[0], "seconds": seconds})
            SAVED.write_text(json.dumps(rows, indent=1) + "\n")
            print(*key.values(), "usable" if found else "NOT usable", seconds, flush=True)


async def report() -> None:
    rows = json.loads(SAVED.read_text())
    by_name = {task.name: task for task in r.tasks()}
    for row in rows:
        what = f"{row['kind']} {row['task']} {row['seed']}"
        if not row["usable"]:
            print(f"- {what}: not usable, {r.why_rejected(row['reply'], row['kind'])}")
        elif row["kind"] == "solution":
            print(f"- {what}: usable")
        else:
            task = by_name[row["task"]]
            numbers = t.numbers_in(task.step.brief(), [])
            runs = await t.run_trials(task.files | task.right, [row["usable"]], numbers)
            good = sum(cell.how == "ok" for cell in runs.cells[0])
            print(f"- {what}: usable, {good} of {t.SEEDS} cases give a result on our right answer")
    print(f"Usable: {sum(bool(row['usable']) for row in rows)} of {len(rows)}")


if __name__ == "__main__":
    r.use_new_tasks()
    if sys.argv[1:] == ["ask"]:
        asyncio.run(ask_again("http://127.0.0.1:11435"))
    else:
        asyncio.run(report())
