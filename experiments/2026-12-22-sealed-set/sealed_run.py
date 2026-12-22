"""Runs the frozen verifier on the sealed set, once. See the README.

    python sealed_run.py freeze    # writes down every fingerprint of the setup, before any task
    python sealed_run.py check     # says whether the setup is still the frozen one
    python sealed_run.py seal      # writes down the fingerprints of the set, if it is as planned
    python sealed_run.py run       # goes on after the last finished task. Shows no result
    python sealed_run.py score     # refuses until every task is finished

The answer key is another file. `seal` counts what is in it and `score` uses it. `run` only
compares its fingerprint, and gives the verifier nothing from it.
"""

from __future__ import annotations

import asyncio
import hashlib
import importlib.metadata
import json
import os
import platform
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Callable, Coroutine, Iterable
from functools import partial
from pathlib import Path
from typing import Any

import aiohttp

from facilitator.core.bars import surely_below
from facilitator.verify import reviewer, second, trials, verdict
from facilitator.verify.evidence import Files, RequirementCheck, run_requirement_checks
from facilitator.verify.reviewer import Ask, ollama, write_checks
from facilitator.verify.second import meets_examples, with_opinion, write_solution, write_trial
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.verdict import Ran, State, Verdict, ending, settle
from facilitator.workspace.sandbox import IMAGE

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
SET = Path.home() / ".local/share/agent-facilitator/sealed-set"
URL = "http://127.0.0.1:11435"
MODEL, CONTEXT = "nemotron-cascade-3:30b", 32768
SEEDS = (1, 2, 3)  # Each is one group of checks, one second solution and one trial.
PARALLEL = 3
MAX_CELSIUS = 78
MOST_LOAD = 0.75  # Of the processors. Above it, a time limit could change a verdict.
RULES = ("strict", "main", "checks alone")  # The first one is the rule that counts.
Row = dict[str, Any]
SMALL_TASKS, MOST_WRONG, MOST_CORRECT = 150, 3, 3
# The least of each kind among the wrong pieces of the small tasks, from the plan.
LEAST = {"wrong": 375, "past the examples": 40, "own past the examples": 20, "loop tasks": 10}


# The setup, and whether it is still the same


def sha(data: bytes | str) -> str:
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def code_files() -> list[Path]:
    source = ROOT / "src" / "facilitator"
    others = [source / "core" / "bars.py", source / "workspace" / "sandbox.py"]
    return [*sorted((source / "verify").glob("*.py")), *others, HERE / "chance.py", Path(__file__)]


def code_prints() -> dict[str, str]:
    return {str(path.relative_to(ROOT)): sha(path.read_bytes()) for path in code_files()}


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
            "most load": MOST_LOAD,
            "groups that must have checks": verdict.MIN_GROUPS, "rule that counts": RULES[0],
        },
        "prompts": {name: sha(text) for name, text in prompts.items()},
        "code": code_prints(),
        "container": image_id(),
        "python": platform.python_version(),
        "packages": {name: importlib.metadata.version(name) for name in ("aiohttp", "pydantic")},
    }  # fmt: skip


def differences(old: Any, new: Any, where: str = "") -> list[str]:
    if isinstance(old, dict) and isinstance(new, dict):
        names = dict.fromkeys([*old, *new])
        return [d for n in names for d in differences(old.get(n), new.get(n), f"{where}/{n}")]
    return [] if old == new else [f"{where}: {old!r} was frozen, and now it is {new!r}"]


def frozen() -> Row:
    found: Row = json.loads((HERE / "setup.json").read_text())
    return found


def refuse(changed: list[str]) -> None:
    if changed:
        raise SystemExit("the setup is not the frozen one:\n" + "\n".join(changed))


async def must_be_frozen(http: aiohttp.ClientSession) -> None:
    refuse(differences(frozen(), await setup(http)))


def fingerprints() -> dict[str, str]:
    """Of the set and the frozen setup, as they are now."""
    files = (SET / "tasks.json", SET / "key.json", HERE / "setup.json")
    return {path.name: sha(path.read_bytes()) for path in files}


def must_be_sealed() -> dict[str, str]:
    published = json.loads((HERE / "set.json").read_text())["fingerprints"]
    now = fingerprints()
    for name, value in now.items():
        if value != published[name]:
            raise SystemExit(f"{name} is not the sealed one")
    return now


def read(name: str) -> Any:
    return json.loads((SET / name).read_bytes())


# The set


def counts(pieces: Iterable[Row]) -> Row:
    """What the plan asks for, counted over the wrong pieces of the small tasks."""
    wrong = [piece for piece in pieces if not piece["correct"] and not piece["large"]]
    own = [piece for piece in wrong if piece["source"] != "planted"]
    return {
        "wrong": len(wrong),
        "own": len(own),
        "agents": dict(sorted(Counter(piece["source"] for piece in own).items())),
        "past the examples": sum(piece["past the examples"] for piece in wrong),
        "own past the examples": sum(piece["past the examples"] for piece in own),
        "loop tasks": len({piece["task"] for piece in wrong if piece["endless"]}),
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


def seal() -> None:
    if (HERE / "set.json").exists():
        raise SystemExit("it is sealed already")
    if (SET / "results").exists():
        raise SystemExit("there are results already")
    tasks, key = read("tasks.json"), read("key.json")
    found = counts(key.values())
    if wrong := malformed(tasks, key) + short_of(found):
        raise SystemExit("not what the plan asks for:\n" + "\n".join(wrong))
    found["tasks"], found["correct"] = len(tasks), sum(piece["correct"] for piece in key.values())
    row = {"fingerprints": fingerprints(), "counts": found}
    (HERE / "set.json").write_text(json.dumps(row, indent=2) + "\n")
    print(json.dumps(row, indent=2))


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


# The run


def nvidia(query: str) -> list[str]:
    done = subprocess.run(
        ["nvidia-smi", query, "--format=csv,noheader,nounits"], capture_output=True, text=True
    )
    return done.stdout.split("\n")[:-1]


async def give_way(http: aiohttp.ClientSession) -> None:
    """Wait while another program computes on the card or it is hot, and free its memory first."""
    freed = False
    while True:
        others = [n for n in nvidia("--query-compute-apps=process_name") if "agent-facil" not in n]
        if not others and int(nvidia("--query-gpu=temperature.gpu")[0]) < MAX_CELSIUS:
            return
        if others and not freed:
            async with http.post(f"{URL}/api/generate", json={"model": MODEL, "keep_alive": 0}):
                freed = True
        await asyncio.sleep(15)


async def quiet() -> None:
    """Wait while other work keeps the processors busy."""
    while os.getloadavg()[0] > MOST_LOAD * (os.cpu_count() or 1):  # noqa: ASYNC110
        await asyncio.sleep(15)


async def undisturbed(compare: Callable[[], Coroutine[Any, Any, Any]]) -> tuple[Any, list[float]]:
    """Compare while the machine is quiet, and again if it was overloaded meanwhile.

    That is decided by the load alone, before anybody has seen a verdict. The sixth time counts.
    """
    loads: list[float] = []
    while True:
        await quiet()
        most = [os.getloadavg()[0]]

        async def watch(most: list[float] = most) -> None:
            while True:
                await asyncio.sleep(5)
                most.append(os.getloadavg()[0])

        watcher = asyncio.create_task(watch())
        try:
            found = await compare()
        finally:
            watcher.cancel()
        loads.append(max(most))
        if loads[-1] <= (os.cpu_count() or 1) or len(loads) == 6:
            return found, loads


async def run() -> None:
    os.nice(15)
    results = SET / "results"
    results.mkdir(exist_ok=True)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=4 * 3600)) as http:
        await must_be_frozen(http)
        prints = must_be_sealed()
        tasks: list[Row] = read("tasks.json")
        model = ollama(http, URL, MODEL, think=True, context=CONTEXT)

        async def ask(prompt: str, schema: Row, seed: int) -> Row:
            await give_way(http)
            await quiet()
            return await model(prompt, schema, seed)

        for task in tasks:
            saved = results / f"{task['name']}.json"
            if saved.exists():
                continue
            began = time.monotonic()
            written = await write(ask, step_of(task), task["files"])
            work, loads = await undisturbed(partial(verify, task, written))
            row = {"task": task["name"], "written": written, "work": work, "loads": loads}
            row["fingerprints"] = prints
            row["seconds"] = round(time.monotonic() - began)
            part = saved.with_suffix(".part")
            part.write_text(json.dumps(row, indent=1) + "\n")
            part.replace(saved)  # A task is either finished or not there.
            print(f"{len(list(results.glob('*.json')))} of {len(tasks)} finished", flush=True)


# The score


def by_task(tasks: Iterable[tuple[int, int]]) -> float:
    sys.path.insert(0, str(HERE))
    from chance import by_task as bet

    return bet(list(tasks))


def score() -> None:
    refuse(differences(frozen()["code"], code_prints(), "/code"))
    prints = must_be_sealed()
    tasks, results = read("tasks.json"), SET / "results"
    if left := [task for task in tasks if not (results / f"{task['name']}.json").exists()]:
        raise SystemExit(f"{len(left)} tasks are not finished, so nothing is shown")
    key = read("key.json")
    pieces: list[Row] = []
    for task in tasks:
        row = json.loads((results / f"{task['name']}.json").read_text())
        if row["fingerprints"] != prints or set(row["work"]) != set(task["work"]):
            raise SystemExit(f"the result of {task['name']} is from another set or setup")
        pieces += [item | key[name] | {"id": name} for name, item in row["work"].items()]
    small = [piece for piece in pieces if not piece["large"]]
    show(small, "The small tasks, which the claim is about")
    show([piece for piece in pieces if piece["large"]], "The larger tasks, apart")
    claim(small)


def count(pieces: list[Row], rule: str, *, correct: bool) -> Counter[str]:
    return Counter(p["states"][rule] for p in pieces if p["correct"] == correct)


def show(pieces: list[Row], title: str) -> None:
    kinds: dict[str, Callable[[Row], bool]] = {
        "all": lambda p: True,
        "an agent's own": lambda p: p["source"] != "planted",
        "planted": lambda p: p["source"] == "planted",
        "no example catches it": lambda p: p["past the examples"],
        "own, and no example catches it": lambda p: (
            p["source"] != "planted" and p["past the examples"]
        ),
        "endless loop": lambda p: p["endless"],
        **{f"by {who}": lambda p, who=who: p["source"] == who
           for who in sorted({p["source"] for p in pieces} - {"planted"})},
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


def claim(pieces: list[Row]) -> bool:
    rule = RULES[0]
    wrong, right = (count(pieces, rule, correct=correct) for correct in (False, True))
    tasks: dict[str, list[bool]] = {}
    for piece in pieces:
        if not piece["correct"]:
            tasks.setdefault(piece["task"], []).append(piece["states"][rule] == "done")
    money = by_task((len(missed), sum(missed)) for missed in tasks.values())
    short = short_of(counts(pieces))
    held = {
        "the set has the wrong pieces that the plan asks for": not short,
        "by piece, surely under 1 in 20 wrong called done":
            surely_below(wrong["done"], wrong.total(), 1 / 20),
        f"by task, the stake grew to {money:.1f} and has to reach 20": money >= 20,
        "at least half of the wrong ones caught": wrong["not_done"] * 2 >= wrong.total(),
        "at most 1 in 10 correct ones rejected": right["not_done"] * 10 <= right.total(),
        "at least half of the correct ones called done": right["done"] * 2 >= right.total(),
    }  # fmt: skip
    print("\n## The claim\n")
    for what, holds in held.items():
        print(f"- {what}: {'yes' if holds else 'NO'}")
    print(f"\nThe verifier is {'CONFIRMED' if all(held.values()) else 'NOT CONFIRMED'}")
    return all(held.values())


async def freeze(*, write_it: bool) -> None:
    async with aiohttp.ClientSession() as http:
        if not write_it:
            await must_be_frozen(http)
            print("the setup is the frozen one")
            return
        if (HERE / "setup.json").exists():
            raise SystemExit("it is frozen already")
        found = json.dumps(await setup(http), indent=2) + "\n"
        (HERE / "setup.json").write_text(found)
        print(f"frozen, fingerprint {sha(found)}")


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) == 2 else ""
    if stage in ("freeze", "check"):
        asyncio.run(freeze(write_it=stage == "freeze"))
    elif stage == "run":
        asyncio.run(run())
    elif stage == "seal":
        seal()
    elif stage == "score":
        score()
    else:
        raise SystemExit(__doc__)
