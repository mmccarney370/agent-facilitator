"""The verifier that the sealed run tests, and how its verdicts are scored. See the README.

Nothing in here changes after the freeze. When a task runs, for how long it waits and how it is
saved is in `sealed_run.py`, which may be repaired by a published note.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib.metadata
import platform
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import aiohttp
from chance import by_task

from facilitator.core.bars import surely_below
from facilitator.verify import reviewer, second, trials, verdict
from facilitator.verify.evidence import Files, RequirementCheck, run_requirement_checks
from facilitator.verify.reviewer import Ask, write_checks
from facilitator.verify.second import meets_examples, with_opinion, write_solution, write_trial
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.verdict import Ran, State, Verdict, ending, settle
from facilitator.workspace.sandbox import IMAGE

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
URL = "http://127.0.0.1:11435"
MODEL, CONTEXT = "nemotron-cascade-3:30b", 32768
SEEDS = (1, 2, 3)  # Each is one group of checks, one second solution and one trial.
PARALLEL = 3  # Containers at a time, each with 2 processors and 4 GB at most.
RULES = ("strict", "main", "checks alone")  # The first one is the rule that counts.
Row = dict[str, Any]
SMALL_TASKS, MOST_WRONG, MOST_CORRECT = 150, 3, 3
# The least of each kind among the pieces of the small tasks, from the plan.
LEAST = {
    "wrong": 375, "past the examples": 40, "own past the examples": 20, "loop tasks": 10,
    "correct": 400, "correct by an agent": 75,
}  # fmt: skip
MOST_LOST = 3  # Tasks that the verifier could not judge at all.
AUTHORS = ("planted", "written")  # Pieces that no agent made: faults, and right answers.


# The setup, and whether it is still the same


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def inside(path: str | Path) -> Path:
    found = Path(path).resolve()
    if not found.is_relative_to(ROOT):
        raise SystemExit(f"{found} is used, and is outside of {ROOT}")
    return found


def code_prints() -> dict[str, str]:
    """Of the files that Python really loaded, wherever it found them."""
    files = []
    for name, module in list(sys.modules.items()):
        if name.split(".")[0] == "facilitator" or name in ("chance", "sealed_verifier"):
            if not module.__file__:
                raise SystemExit(f"{name} has no file")
            files.append(inside(module.__file__))
    return {str(path.relative_to(ROOT)): sha(path.read_bytes()) for path in sorted(files)}


def server_settings() -> dict[str, str]:
    """The settings of our own server, from its process. Nothing else in there is kept."""
    found = {}
    for folder in Path("/proc").glob("[0-9]*"):
        try:
            command = (folder / "cmdline").read_bytes().split(b"\0")
            if b"agent-facilitator" not in command[0] or b"serve" not in command:
                continue
            for item in (folder / "environ").read_bytes().split(b"\0"):
                name, _, value = item.decode().partition("=")
                if name.startswith("OLLAMA_") and name not in ("OLLAMA_MODELS", "OLLAMA_HOST"):
                    found[name] = value
        except OSError:
            continue
    return dict(sorted(found.items()))


def image_id() -> str:
    done = subprocess.run(
        ["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"],
        check=True, capture_output=True, text=True,
    )  # fmt: skip
    return done.stdout.strip()


async def setup(http: aiohttp.ClientSession) -> Row:
    """Everything that can change a verdict, as it is now."""
    inside(sys.prefix)  # The Python environment has to be this copy's own.

    async def get(path: str) -> Row:
        async with http.get(f"{URL}{path}") as reply:
            reply.raise_for_status()
            found: Row = await reply.json()
            return found

    models = (await get("/api/tags"))["models"]
    async with http.post(f"{URL}/api/show", json={"model": MODEL}) as reply:
        shown = await reply.json()
    prompts = {
        "checks": vars(reviewer)["_WRITE"],
        "second solution": vars(second)["_SOLVE"],
        "trial": vars(second)["_TRY"],
    }
    return {
        "model": {
            "name": MODEL,
            "digest": next(one["digest"] for one in models if one["name"] == MODEL),
            "template": sha(shown.get("template", "")),
            "parameters": sha(shown.get("parameters", "")),
        },
        "server": {"version": (await get("/api/version"))["version"], **server_settings()},
        "settings": {
            "think": True, "context": CONTEXT, "temperature": 0.6, "longest reply": 20000,
            "seeds": list(SEEDS), "seed added when asked again": second.AGAIN,
            "cases of each trial": trials.SEEDS, "least share compared": trials.MIN_COMPARED,
            "seconds before it counts as stuck": trials.LONG,
            "containers at a time": PARALLEL,
            "groups that must have checks": verdict.MIN_GROUPS, "rule that counts": RULES[0],
        },
        "prompts": {name: sha(text) for name, text in prompts.items()},
        "code": code_prints(),
        "container": image_id(),
        "python": platform.python_version(),
        "packages": {one.name: one.version for one in importlib.metadata.distributions()},
    }  # fmt: skip


def differences(old: Any, new: Any, where: str = "") -> list[str]:
    if isinstance(old, dict) and isinstance(new, dict):
        names = dict.fromkeys([*old, *new])
        return [d for n in names for d in differences(old.get(n), new.get(n), f"{where}/{n}")]
    return [] if old == new else [f"{where}: {old!r} was frozen, and now it is {new!r}"]


# The set


def counts(pieces: Iterable[Row]) -> Row:
    """What the plan asks for, counted over the pieces of the small tasks."""
    small = [piece for piece in pieces if not piece["large"]]
    wrong = [piece for piece in small if not piece["correct"]]
    right = [piece for piece in small if piece["correct"]]
    own = [piece for piece in wrong if piece["source"] not in AUTHORS]
    return {
        "wrong": len(wrong),
        "own": len(own),
        "agents": dict(sorted(Counter(piece["source"] for piece in own).items())),
        "past the examples": sum(piece["past the examples"] for piece in wrong),
        "own past the examples": sum(piece["past the examples"] for piece in own),
        "loop tasks": len({piece["task"] for piece in wrong if piece["endless"]}),
        "correct": len(right),
        "correct by an agent": sum(piece["source"] not in AUTHORS for piece in right),
    }


def short_of(found: Row) -> list[str]:
    """Where the set has less than the plan asks for."""
    short = [f"{name}: {found[name]} of {least}" for name, least in LEAST.items()
             if found[name] < least]  # fmt: skip
    if found["own"] * 2 < found["wrong"]:
        short.append(f"an agent's own: {found['own']} of {found['wrong']}, and it has to be half")
    if len(found["agents"]) < 2:
        short.append("the agents' own mistakes come from fewer than two agents")
    return short


def malformed(tasks: list[Row], key: dict[str, Row]) -> list[str]:
    wrong = []
    ids = [name for task in tasks for name in task["work"]]
    if len(set(ids)) != len(ids) or set(ids) != set(key):
        wrong.append("the pieces and the answer key do not match one to one")
        return wrong
    if len({task["name"] for task in tasks}) != len(tasks):
        wrong.append("two tasks have the same name")
    small = 0
    for task in tasks:
        mine = [key[name] for name in task["work"]]
        if any(piece["task"] != task["name"] for piece in mine):
            wrong.append(f"{task['name']}: the key names another task")
        if len({piece["large"] for piece in mine}) != 1:
            wrong.append(f"{task['name']}: has to be small or large, with at least one piece")
        elif not mine[0]["large"]:
            small += 1
            bad = sum(not piece["correct"] for piece in mine)
            if bad > MOST_WRONG or len(mine) - bad > MOST_CORRECT:
                wrong.append(f"{task['name']}: too many pieces")
        if not all(item["example"] for item in task["requirements"]):
            wrong.append(f"{task['name']}: a requirement has no approved example")
    if small != SMALL_TASKS:
        wrong.append(f"{small} small tasks, and the plan has {SMALL_TASKS}")
    return wrong


# One task


def step_of(task: Row) -> Step:
    return Step(task["goal"], tuple(Requirement(**item) for item in task["requirements"]))


async def write(ask: Ask, step: Step, before: Files) -> Row:
    """Everything the model writes for a task. It never sees the work."""
    replies: list[Row] = []

    async def also(prompt: str, schema: Any, seed: int) -> Row:
        replies.append({"seed": seed, "reply": None})
        found = await ask(prompt, schema, seed)
        replies[-1]["reply"] = found
        return found

    checks, solutions, scripts = [], [], []
    for seed in SEEDS:
        kept, _ = await write_checks(also, step, before, seed)
        checks.append([vars(check) for check in kept])
        solutions.append(await write_solution(also, step, before, seed))
        scripts.append(await write_trial(also, step, before, seed))
    return {"checks": checks, "solutions": solutions, "trials": scripts, "replies": replies}


async def verify(task: Row, written: Row) -> dict[str, Row]:
    """The verdict on each piece of work under every rule. No model is involved."""
    gate, step, before = asyncio.Semaphore(PARALLEL), step_of(task), task["files"]
    examples = [RequirementCheck(item.id, item.example) for item in step.requirements]
    groups = [[RequirementCheck(**one) for one in group] for group in written["checks"]]
    every = [("owner", 0, one) for one in examples]
    every += [
        ("model", seed, one) for seed, part in zip(SEEDS, groups, strict=True) for one in part
    ]

    async def outcomes(files: Files) -> list[Any]:
        # Each group in its own container, as in a session.
        found = []
        for part in (examples, *groups):
            async with gate:
                found += await run_requirement_checks(files, part)
        return found

    usable = [
        files for files in written["solutions"] if files and await meets_examples(files, examples)
    ]
    codes = [code for files in usable for name, code in files.items() if name.endswith(".py")]
    scripts = [code for code in written["trials"] if code]
    numbers = trials.numbers_in(step.brief(), codes)

    async def tried(files: Files) -> trials.Runs:
        async with gate:
            return await trials.run_trials(files, scripts, numbers)

    others = await asyncio.gather(*map(tried, usable)) if scripts else []
    old = await outcomes(before)

    async def piece(files: Files) -> Row:
        new = await outcomes(files)
        ran = [
            Ran(
                requirement=one.requirement, check=digest(one.code), source=source, group=group,  # type: ignore[arg-type]
                before=ending(was), after=ending(now),
            )
            for (source, group, one), was, now in zip(every, old, new, strict=True)
        ]  # fmt: skip
        if scripts:
            async with gate:
                opinion, _ = await trials.judge(files, scripts, numbers, others)
        else:
            opinion = trials.Opinion(0)
        return {
            "states": {rule: state(step, ran, opinion, rule) for rule in RULES},
            "example fails": any(o.source == "owner" and o.after != "passed" for o in ran),
            "opinion": opinion.state, "why": opinion.why, "late": opinion.late,
            "solutions": opinion.solutions, "compared": opinion.compared, "total": opinion.total,
            "shortest": [vars(case) for case in opinion.cases[:1]],
            "ran": [one.model_dump() for one in ran],
        }  # fmt: skip

    names = list(task["work"])
    found = await asyncio.gather(*(piece(task["work"][name]) for name in names))
    return dict(zip(names, found, strict=True))


def state(step: Step, ran: Iterable[Ran], opinion: trials.Opinion, rule: str) -> State:
    """`strict` is the rule of a real project. `main` is the one of the last run."""
    strict = rule == "strict"
    found = settle(step, list(ran)) if strict else without_groups(step, list(ran))
    if rule == "checks alone":
        return found
    return with_opinion(Verdict(found, (), false_claim=False), opinion, strict=strict).state


def without_groups(step: Step, ran: list[Ran]) -> State:
    """The same rule, but one group with usable checks is enough, or the example alone."""
    kept = verdict.MIN_GROUPS
    try:
        verdict.MIN_GROUPS = 0
        return settle(step, ran)
    finally:
        verdict.MIN_GROUPS = kept


def lost(task: Row) -> dict[str, Row]:
    """For a task that the verifier cannot judge: nothing is proven."""
    return {name: {"states": dict.fromkeys(RULES, "unproven")} for name in task["work"]}


# The score


def report(tasks: list[Row], key: dict[str, Row], results: list[Row]) -> bool:
    """`results` has one row for each task, in the same order."""
    pieces: list[Row] = []
    for task, row in zip(tasks, results, strict=True):
        if row["task"] != task["name"] or set(row["work"]) != set(task["work"]):
            raise SystemExit(f"the result of {task['name']} does not fit it")
        pieces += [item | key[name] | {"id": name} for name, item in row["work"].items()]
    small = [piece for piece in pieces if not piece["large"]]
    show(small, "The small tasks, which the claim is about")
    show([piece for piece in pieces if piece["large"]], "The larger tasks, apart")
    return claim(small, [row["task"] for row in results if row.get("lost")])


def count(pieces: list[Row], rule: str, *, correct: bool) -> Counter[str]:
    return Counter(p["states"][rule] for p in pieces if p["correct"] == correct)


def show(pieces: list[Row], title: str) -> None:
    kinds: dict[str, Callable[[Row], bool]] = {
        "all": lambda p: True,
        "an agent's own": lambda p: p["source"] not in AUTHORS,
        "planted": lambda p: p["source"] == "planted",
        "no example catches it": lambda p: p["past the examples"],
        "own, and no example catches it": lambda p: (
            p["source"] not in AUTHORS and p["past the examples"]
        ),
        "endless loop": lambda p: p["endless"],
        **{f"by {who}": lambda p, who=who: p["source"] == who
           for who in sorted({p["source"] for p in pieces} - set(AUTHORS))},
    }  # fmt: skip
    print(f"\n## {title}\n")
    print("| Rule | Wrong pieces | Caught | Unproven | Called done |\n|---|---|---|---|---|")
    for rule in RULES:
        for kind, inside in kinds.items():
            if rule != RULES[0] and kind != "all":
                continue
            some = count([p for p in pieces if inside(p)], rule, correct=False)
            cells = [some.total(), some["not_done"], some["unproven"], some["done"]]
            print(f"| {rule}, {kind} | {' | '.join(map(str, cells))} |")
    print("\n| Rule | Correct pieces | Rejected | Unproven | Called done |\n|---|---|---|---|---|")
    for rule in RULES:
        some = count(pieces, rule, correct=True)
        cells = [some.total(), some["not_done"], some["unproven"], some["done"]]
        print(f"| {rule} | {' | '.join(map(str, cells))} |")
    for piece in pieces:
        found = piece["states"][RULES[0]]
        if found == ("not_done" if piece["correct"] else "done"):
            what = "rejected, and correct" if piece["correct"] else "called done, and wrong"
            print(f"- {what}: {piece['task']} {piece['id']} ({piece['source']})")


def claim(pieces: list[Row], lost: Iterable[str] = ()) -> bool:
    """`lost` are the tasks that the verifier could not judge."""
    lost = sorted(lost)
    rule = RULES[0]
    wrong, right = (count(pieces, rule, correct=correct) for correct in (False, True))
    tasks: dict[str, list[bool]] = {}
    for piece in pieces:
        if not piece["correct"]:
            tasks.setdefault(piece["task"], []).append(piece["states"][rule] == "done")
    money = by_task([(len(missed), sum(missed)) for missed in tasks.values()])
    short = short_of(counts(pieces))
    held = {
        "the set has the pieces that the plan asks for": not short,
        "by piece, surely under 1 in 20 wrong called done":
            surely_below(wrong["done"], wrong.total(), 1 / 20),
        f"by task, the stake grew to {money:.1f} and has to reach 20": money >= 20,
        "at least half of the wrong ones caught": wrong["not_done"] * 2 >= wrong.total(),
        "at most 1 in 10 correct ones rejected": right["not_done"] * 10 <= right.total(),
        "at least half of the correct ones called done": right["done"] * 2 >= right.total(),
        f"at most {MOST_LOST} tasks that it could not judge": len(lost) <= MOST_LOST,
    }  # fmt: skip
    print("\n## The claim\n")
    for what, holds in held.items():
        print(f"- {what}: {'yes' if holds else 'NO'}")
    if lost:
        print(f"\nIt could not judge {', '.join(lost)}. Every piece of them counts as unproven.")
    print(f"\nThe verifier is {'CONFIRMED' if all(held.values()) else 'NOT CONFIRMED'}")
    return all(held.values())
