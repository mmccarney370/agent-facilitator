"""Does the sealed runner give the verdicts of the last run, from the replies saved then?

python replay.py part 0 2 FILE    # every second of the sixteen tasks, from the first. No model
python replay.py show FILE FILE   # what they give together, next to the last run
"""

import asyncio
import json
import sys
import tempfile
from functools import partial
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
LAST = HERE.parent / "2026-12-21-second-solution"
sys.path[:0] = [str(HERE), str(LAST)]

import aiohttp  # noqa: E402
import run_second as r  # noqa: E402
import sealed_run as s  # noqa: E402
import sealed_verifier as v  # noqa: E402

from facilitator.verify.reviewer import NoAnswer  # noqa: E402

first: Any = vars(r)["first"]


def then() -> dict[str, dict[str, str]]:
    """The verdict on each piece in the last run, from what was saved then and by its own code."""
    checks = json.loads((LAST / "checks-examples.json").read_text())
    owner = {row["task"]: row for row in json.loads((LAST / "example-outcomes.json").read_text())}
    found = {}
    for row in r.load("opinions"):
        sets = [one for one in checks if one["task"] == row["task"]]
        needs = vars(r)["run_writers"].BY_NAME[row["task"]].step.requirements
        for name, item in row["work"].items():
            state = first.judge(sets, owner[row["task"]], name, False, True, False)
            thin = any(
                sum(first.opinion(one, name, need, False, False) != "nothing" for one in sets) < 2
                for need in needs
            )
            strict = r.held_back(state, item, "strict")
            found[name] = {
                "strict": "unproven" if strict == "done" and thin else strict,
                "main": r.held_back(state, item, "two agree"),
                "checks alone": state,
            }
    return found


async def replay(first_one: int, step_by: int, out: Path) -> None:
    s.SET = Path(tempfile.mkdtemp())  # Not the sealed set.
    r.use_new_tasks()
    checks = json.loads((LAST / "checks-examples.json").read_text())
    second = r.load("second")
    key = {item["id"]: item["correct"] for item in json.loads(first.WORK.read_text())}
    rows, waiting = [], s.Waiting()

    async def one(task: Any, http: aiohttp.ClientSession) -> None:
        step = first.with_examples(task.name, task.step)
        mine = {row["seed"]: row for row in second if row["task"] == task.name}
        sets = {row["seed"]: row for row in checks if row["task"] == task.name}

        async def ask(prompt: str, schema: Any, seed: int) -> Any:
            wanted = schema["properties"]
            if "checks" in wanted:
                names = ("requirement", "code")
                return {"checks": [{n: c[n] for n in names} for c in sets[seed]["checks"]]}
            kind = "solution" if "files" in wanted else "trial"
            if seed not in mine or not mine[seed][kind]:
                raise NoAnswer  # The last run did not ask again.
            if kind == "trial":
                return {"code": mine[seed][kind]}
            return {"files": [{"path": p, "code": c} for p, c in mine[seed][kind].items()]}

        work = {i: files for i, of, files in vars(r)["run_writers"].all_work() if of == task.name}
        data = {
            "name": task.name, "files": task.files, "goal": step.goal, "work": work,
            "requirements": [vars(item) for item in step.requirements],
        }  # fmt: skip
        written = await v.write(ask, v.step_of(data), task.files)
        found, why = await s.undisturbed(partial(v.verify, data, written), http, waiting)
        for name, item in found.items():
            extra = {"correct": key.get(name, True), "source": "planted", "endless": False}
            extra |= {"past the examples": not item["example fails"], "large": False}
            rows.append(item | extra | {"id": name, "task": task.name})
        print("replayed", task.name, len(found), "disturbed by", why or "nothing", flush=True)

    async with aiohttp.ClientSession() as http:
        for task in list(r.tasks())[first_one::step_by]:
            await one(task, http)
    out.write_text(json.dumps(rows))


def show(files: list[Path]) -> None:
    rows = [row for file in files for row in json.loads(file.read_text())]
    v.show(rows, "The last run again, by the sealed runner")
    v.claim(rows)
    r.use_new_tasks()
    old = then()
    assert len(old) == len(rows)
    print("\n## Piece by piece\n")
    other = [
        f"- {row['id']}, {rule}: {old[row['id']][rule]} then, {row['states'][rule]} now. "
        f"{row['why']}"
        for row in rows
        for rule in v.RULES
        if row["states"][rule] != old[row["id"]][rule]
    ]
    print(f"{len(other)} of {len(rows) * len(v.RULES)} verdicts differ")
    print("\n".join(other))


if __name__ == "__main__":
    if sys.argv[1] == "part":
        asyncio.run(replay(int(sys.argv[2]), int(sys.argv[3]), Path(sys.argv[4])))
    else:
        show([Path(name) for name in sys.argv[2:]])
