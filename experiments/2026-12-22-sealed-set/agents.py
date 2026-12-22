"""Has two free agents do the sealed tasks, and counts their mistakes. Shows only counts.

    python agents.py smoke              # one old task with each agent, to find faults here
    python agents.py limit              # how long both need on old tasks, for the new time limit
    python agents.py work BATCH TRIES MINUTES  # each agent does each task that often. Goes on
    python agents.py draft BATCH        # Nemotron drafts an example for each requirement
    python agents.py approve BATCH      # a fresh session approves or corrects them
    python agents.py grade BATCH        # runs both authors' tests on all work
    python agents.py settle BATCH       # a fresh session reads work on which the tests differ
    python agents.py settled BATCH      # what came of it, checked by code. Then grade again
    python agents.py count BATCH        # the counts, and whether there are enough mistakes

Nothing here is part of the frozen setup: it makes the set, and never sees a verdict.
"""

from __future__ import annotations

import ast
import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Callable, Coroutine, Iterable
from dataclasses import replace
from pathlib import Path
from typing import Any

import aiohttp
import authors
from authors import code_in, fresh, put_away, session
from pydantic import SecretStr
from sealed_run import CALM, processor_time, put, share

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent / "2026-12-22-agent-alone"))

import alone  # noqa: E402

from facilitator.agents.base import MessageChunk  # noqa: E402
from facilitator.agents.sandboxed import sandboxed_claude  # noqa: E402
from facilitator.agents.turn import TurnLimits, run_turn  # noqa: E402
from facilitator.policy.permissions import EditsWithinRoot  # noqa: E402
from facilitator.verify.evidence import (  # noqa: E402
    RequirementCheck,
    run_requirement_checks,
)
from facilitator.verify.reviewer import _defect, draft_examples, ollama  # noqa: E402
from facilitator.verify.step import Requirement, Step  # noqa: E402
from facilitator.workspace.credential_proxy import ANTHROPIC  # noqa: E402
from facilitator.workspace.sandbox import WORKSPACE  # noqa: E402

AGENTS = {"qwen": "qwen3.5:9b", "gemma": "gemma4:12b"}
WRITER, WRITER_CONTEXT = "nemotron-cascade-3:30b", 32768
MINUTES = 3
# As in the last run, word for word.
RULES = """

Your working directory is {root}. You can read and edit files there. You cannot run commands, so \
check your work by reading it.
When you are finished, end your answer with a line that is exactly "COMPLETE: yes" if every
requirement is met, or "COMPLETE: no" if not."""
# What ten tasks have to give, decided before any agent did one. See the README.
LEAST = {"wrong": 13, "tasks with correct work": 5, "wrong, and no example catches it": 1}
MOST_WRONG = 3  # From one task, as in the set.
Row = dict[str, Any]
Files = dict[str, str]


def place(batch: str) -> Path:
    return authors.KEPT / batch


def names(batch: str) -> list[str]:
    """The tasks that are still in: not those that a session or code dropped."""
    return [
        path.name for path in sorted((place(batch) / "first").glob("[0-9]*"))
        if not any("dropped" in outcome(batch, path.name, w) for w in ("settled", "settled-work"))
    ]  # fmt: skip


def outcome(batch: str, task: str, where: str) -> str:
    folder = place(batch) / where / task
    if not folder.exists():
        return "never settled"
    return str(json.loads((folder / "checked.json").read_text()))


def brief_of(batch: str, task: str) -> Step:
    folder = place(batch) / "first" / task
    for where in ("settled", "settled-work"):
        if outcome(batch, task, where) == "reworded":
            folder = place(batch) / where / task
    row = json.loads((folder / "task.json").read_text())
    kept = ("id", "text", "unchanged")
    return Step(
        row["goal"],
        tuple(Requirement(**{k: q[k] for k in kept if k in q}) for q in row["requirements"]),
    )


def before(batch: str, task: str) -> Files:
    folder = place(batch) / "first" / task / "before"
    return code_in(folder) if folder.exists() else {}


def tests_of(batch: str, task: str) -> list[Path]:
    """Both authors' tests, or the one set on which a session settled."""
    for where in ("settled-work", "settled"):
        if outcome(batch, task, where) in ("kept", "reworded"):
            return [place(batch) / where / task / "final.py"]
    return [place(batch) / who / task / "tests.py" for who in ("first", "second")]


# The agents' work


# The model was reached and wrote what nobody can use: a tool call that cannot be read, or the same
# words without end. The server says so with a 500. These are all of its messages of that kind.
OWN_MISTAKES = (
    "invalid arguments in call to tool", "error parsing tool call", "token repeat limit reached",
)  # fmt: skip


# The time limit for every try after the first two of part two. See the README.
LIMITS, OLD_TASKS = (5, 10, 15, 20), 8


def finished(row: Row) -> bool:
    """The agent ended by itself: no time limit, and nothing broke off."""
    return not row["cut off"] and row["ended"] == "finished"


def own_mistake(text: str) -> bool:
    return any(one in text for one in OWN_MISTAKES)


async def one_try(
    step: Step, files: Files, model: str, gate: alone.Gate, url: str, minutes: float = MINUTES
) -> Row:
    with tempfile.TemporaryDirectory(prefix="facilitator-work-") as temp:
        folder = Path(temp)
        for name, content in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(content)
        await gate.give_way()
        asked, broke = gate.requests, len(gate.failures)
        upstream = replace(ANTHROPIC, base_url=url)
        async with sandboxed_claude(folder, upstream, SecretStr("ollama"), model) as (agent, _):
            talk = await agent.new_session()
            began, held = time.monotonic(), gate.held()

            def own() -> float:
                return time.monotonic() - began - (gate.held() - held)

            # Waiting for other work on the machine is not counted.
            limits = TurnLimits(wall=7 * 86400, idle=7 * 86400)
            turn = await run_turn(
                agent, talk, step.brief() + RULES.format(root=WORKSPACE),
                EditsWithinRoot(WORKSPACE), limits, lambda: own() >= minutes * 60,
            )  # fmt: skip
            seconds = round(own())
        failures = [text for text in gate.failures[broke:] if not own_mistake(text)]
        if gate.requests == asked or any(re.search(r"\s5\d\d\s", text[:80]) for text in failures):
            raise SystemExit(f"a fault of ours: the model was not reached properly: {failures}")
        said = "".join(e.text for e in turn.events if isinstance(e, MessageChunk))
        claims = re.findall(r"COMPLETE:\W*(yes|no)\b", said, re.I)
        after = {
            str(path.relative_to(folder)): path.read_text(errors="replace")
            for path in sorted(folder.rglob("*.py"))
            if path.is_file() and not path.is_symlink()
        }
        return {
            "files": after, "changed": after != files, "seconds": seconds, "minutes": minutes,
            "ended": turn.ended.reason, "cut off": turn.stopped_by == "change_limit",
            "claimed": claims[-1].lower() if claims else "none",
            "unusable calls": len(gate.failures) - broke - len(failures),
            "transcript": alone.transcript(turn.events),
        }  # fmt: skip


async def work(batch: str, tries: int, minutes: float) -> None:
    for who, model in AGENTS.items():
        alone.MODEL = model  # The gate unloads this one when it gives way.
        gate = alone.Gate()
        async with gate as url:
            await gate.give_way()
            await alone.context_is_right()
            for number in range(1, tries + 1):
                for task in names(batch):
                    path = place(batch) / "work" / f"{who}-{task}-{number}.json"
                    step, files = brief_of(batch, task), before(batch, task)
                    # Work on words that were changed since is done again.
                    if path.exists() and json.loads(path.read_text())["brief"] == step.brief():
                        continue
                    row = await one_try(step, files, model, gate, url, minutes)
                    named = {"agent": who, "task": task, "brief": step.brief()}
                    path.parent.mkdir(exist_ok=True)
                    put(path, named | row)
                print(who, "try", number, "of all tasks is done", flush=True)


def shortest(seconds: dict[str, list[float | None]]) -> int | None:
    """The new limit by its rule: the shortest with which 3 in 4 tries of each agent end."""
    for minutes in LIMITS:
        if all(
            sum(one is not None and one <= minutes * 60 for one in tries) >= len(tries) * 3 / 4
            for tries in seconds.values()
        ):
            return minutes
    return None


async def limit() -> None:
    """Both agents do old tasks that are not in the set. Only the time is looked at."""
    sys.path.append(str(HERE.parent / "2026-12-21-second-solution"))
    from sixteen_tasks import TASKS

    folder = authors.KEPT.parent / "time-limit"
    folder.mkdir(exist_ok=True)
    for number, task in enumerate(TASKS[:OLD_TASKS], 1):
        for who, model in AGENTS.items():
            path = folder / f"{who}-{number}.json"
            while not path.exists():
                alone.MODEL = model
                gate = alone.Gate()
                async with gate as url:
                    await gate.give_way()
                    await alone.context_is_right()
                    held = gate.held()
                    trying = asyncio.create_task(
                        one_try(task.step, task.files, model, gate, url, LIMITS[-1])
                    )
                    # Ours uses about a quarter. A minute with more than half is other work.
                    busy = await busy_until(trying, 60, 0.5)
                    row = await trying
                if busy or gate.held() > held:
                    print("the machine was busy, so this try does not count", flush=True)
                    await calm(5)
                    continue
                put(path, {"agent": who, "task": task.name} | row)
    rows = [json.loads(path.read_text()) for path in sorted(folder.glob("*.json"))]
    seconds: dict[str, list[float | None]] = {
        who: [row["seconds"] if finished(row) else None for row in rows if row["agent"] == who]
        for who in AGENTS
    }
    print(json.dumps({"seconds, or null if it did not end": seconds, "limit": shortest(seconds)}))


async def smoke() -> None:
    sys.path.append(str(HERE.parent / "2026-12-21-second-solution"))
    from sixteen_tasks import TASKS

    task = next(task for task in TASKS if task.name == "votes")
    for model in AGENTS.values():
        alone.MODEL = model
        gate = alone.Gate()
        async with gate as url:
            await alone.context_is_right()
            row = await one_try(task.step, task.files, model, gate, url)
        print(model, {k: v for k, v in row.items() if k not in ("files", "transcript")}, flush=True)


# The approved examples


async def draft(batch: str) -> None:
    path = place(batch) / "drafts.json"
    drafts = json.loads(path.read_text()) if path.exists() else {}
    alone.MODEL = WRITER
    gate = alone.Gate()
    async with (
        gate as url,
        aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None)) as http,
    ):
        ask = ollama(http, url, WRITER, think=True, context=WRITER_CONTEXT)
        for task in names(batch):
            if task not in drafts:
                step = brief_of(batch, task)
                drafts[task] = await draft_examples(ask, step, before(batch, task), 1)
                put(path, drafts)
    asked = sum(len(brief_of(batch, task).requirements) for task in names(batch))
    print(json.dumps({"requirements": asked, "drafts": sum(map(len, drafts.values()))}))


def right_answers(batch: str, task: str) -> dict[str, Files]:
    """Both authors' answers, but not one that a session found to be wrong."""
    base, found = before(batch, task), {}
    for name, who in (("right-a", "first"), ("right-b", "second")):
        found[name] = base | code_in(place(batch) / who / task / "right")
    for where in ("settled", "settled-work"):
        if outcome(batch, task, where) in ("kept", "reworded"):
            told = json.loads((place(batch) / where / task / "settled.json").read_text())
            for name in set(found) & set(told["at_fault"]):
                found[name] = base | code_in(place(batch) / where / task / "right")
    return found


# What says that a time limit ended it: ours, or one in the tests themselves.
LATE = ("timed out", "TimeoutExpired", "TimeoutError")
late: Counter[str] = Counter()


async def busy_until(done: asyncio.Task[Any], seconds: float, most: float = CALM) -> bool:
    """Whether the processors were busy in any stretch of time before `done` was."""
    busy, old = False, processor_time()
    while not done.done():
        await asyncio.wait({done}, timeout=seconds)
        new = processor_time()
        if new[1] - old[1] >= 100:  # A second of one processor. Less says nothing.
            busy, old = busy or share(old, new) > most, new
    return busy


async def calm(seconds: float) -> None:
    while True:
        old = processor_time()
        await asyncio.sleep(seconds)
        if share(old, processor_time()) <= CALM:
            return


async def fairly[T](
    compare: Callable[[], Coroutine[Any, Any, T]], texts: Callable[[T], Iterable[str]],
    seconds: float = 5,
) -> T:  # fmt: skip
    """Run it. If a time limit ended it while the machine was busy, wait and run it again.

    The same for right and for wrong work. Only the time limit and the machine decide it.
    """
    while True:
        work = asyncio.create_task(compare())
        busy = await busy_until(work, seconds)
        result = await work
        if not any(sign in text for text in texts(result) for sign in LATE):
            return result
        if not busy:
            late["timeouts on a calm machine, which count"] += 1
            return result
        late["timeouts on a busy machine, done again"] += 1
        print("a timeout on a busy machine: it is done again when it is calm", flush=True)
        await calm(seconds)


_tried = authors.tried


async def tried(files: Files, tests: Path) -> str:
    return await fairly(lambda: _tried(files, tests), lambda end: [end])


vars(authors)["tried"] = tried  # Also where the authors' script compares.


async def outcomes(files: Files, examples: dict[str, str]) -> dict[str, str]:
    checks = [RequirementCheck(name, code) for name, code in examples.items()]
    if not checks:
        return {}
    ran = await fairly(
        lambda: run_requirement_checks(files, checks), lambda all: [one.detail for one in all]
    )
    return {check.requirement: one.outcome for check, one in zip(checks, ran, strict=True)}


async def lay_out_examples(batch: str, folder: Path) -> None:
    drafts = json.loads((place(batch) / "drafts.json").read_text())
    for task in names(batch):
        to, step = folder / task, brief_of(batch, task)
        to.mkdir()
        rows = [{"id": q.id, "text": q.text, "unchanged": q.unchanged} for q in step.requirements]
        (to / "task.json").write_text(json.dumps({"goal": step.goal, "requirements": rows}))
        (to / "drafts.json").write_text(json.dumps(drafts[task], indent=1))
        lines = []
        for name, files in {"before": before(batch, task), **right_answers(batch, task)}.items():
            for inside, content in files.items():
                (to / name / inside).parent.mkdir(parents=True, exist_ok=True)
                (to / name / inside).write_text(content)
            if name != "before":
                for which, end in (await outcomes(files, drafts[task])).items():
                    lines.append(f"the draft for {which} on {name}: {end}")
        (to / "what-happened.txt").write_text("\n".join(lines))


async def check_examples(batch: str) -> dict[str, int]:
    """Code decides whether what the session handed in can be used. Only that is kept."""
    found: Counter[str] = Counter()
    kept, unusable = {}, []
    for task in names(batch):
        step, folder = brief_of(batch, task), place(batch) / "examples" / task
        path = folder / "examples.json"
        told = json.loads(path.read_text()) if path.exists() else {"examples": {}, "changed": {}}
        drafted = json.loads((folder / "drafts.json").read_text())
        examples = told["examples"]
        good = all(
            q.id in examples
            and _defect(RequirementCheck(q.id, examples[q.id]), step, before(batch, task)) is None
            for q in step.requirements
        ) and len(examples) == len(step.requirements)
        for files in right_answers(batch, task).values() if good else []:
            good = good and set((await outcomes(files, examples)).values()) == {"passed"}
        for name, why in told["changed"].items():
            found[f"changed: {why if why in ('refuses', 'misses', 'absent') else 'other'}"] += 1
            found["said to be changed, but the same"] += drafted.get(name) == examples.get(name)
        found["changed without saying so"] += sum(
            code != drafted.get(name) and name not in told["changed"]
            for name, code in examples.items()
        )
        found["examples"] += len(examples)
        if good:
            kept[task] = examples
        else:
            unusable.append(task)
    found["tasks whose examples can be used"] = len(kept)
    found["tasks whose examples cannot"] = len(unusable)
    put(place(batch) / "examples.json", kept)
    return found


def approve(batch: str) -> None:
    folder, log = fresh(f"{batch}-d"), place(batch) / "stand-in.jsonl"
    asyncio.run(lay_out_examples(batch, folder))
    how = session((HERE / "brief-for-the-stand-in.md").read_text(), folder, log)
    put_away(folder, place(batch) / "examples")
    authors.report(log, folder, how)
    print(json.dumps(asyncio.run(check_examples(batch)), indent=1))
    print(json.dumps(late, indent=1))


# What the work is worth


def same(files: Files) -> str:
    """Two pieces are the same if only comments, spaces and layout differ."""
    parts = []
    for name, text in sorted(files.items()):
        try:
            text = ast.dump(ast.parse(text))
        except (SyntaxError, ValueError):
            pass
        parts.append(f"{name}\0{text}")
    return "\0".join(parts)


def readable(files: Files) -> bool:
    try:
        for text in files.values():
            ast.parse(text)
    except (SyntaxError, ValueError):
        return False
    return True


async def grade(batch: str) -> None:
    """Each piece is right, wrong or doubted, if one set of tests accepts it and one does not."""
    gate = asyncio.Semaphore(3)
    ready = json.loads((place(batch) / "examples.json").read_text())
    found: Counter[str] = Counter()
    slow: set[int] = set()  # Work that a time limit ended, on a calm machine.

    async def passes(files: Files, tests: Path) -> bool:
        ends = []
        async with gate:
            told = await tried(files, tests)
            ends.append(not told)
            if told:  # Once more, because some work ends differently each time.
                told = await tried(files, tests)
                ends.append(not told)
        found["tests that ended differently the second time"] += len(set(ends)) > 1
        if any(sign in told for sign in LATE):
            slow.add(id(files))
        return any(ends)

    async def one(path: Path) -> None:
        row = json.loads(path.read_text())
        if row["task"] not in names(batch):
            row["label"] = "of a dropped task"
        elif row["brief"] != brief_of(batch, row["task"]).brief():
            row["label"] = "of older words"
        elif not row["changed"]:
            row["label"] = "nothing done"
        else:
            tests = tests_of(batch, row["task"])
            good = await asyncio.gather(*(passes(row["files"], test) for test in tests))
            row["label"] = "right" if all(good) else "doubted" if any(good) else "wrong"
            row["too slow"] = id(row["files"]) in slow
            examples = ready.get(row["task"])
            row["caught"] = None
            if examples:
                async with gate:
                    ends = await outcomes(row["files"], examples)
                row["caught"] = set(ends.values()) != {"passed"}
        found[row["label"]] += 1
        put(path, row)

    await asyncio.gather(*map(one, sorted((place(batch) / "work").glob("*.json"))))
    print(json.dumps(found, indent=1))
    print(json.dumps(late, indent=1))


def different(rows: Iterable[Row]) -> list[Row]:
    """Identical work on a task counts once, also when both agents gave it.

    If one of them ended by itself with it, it is finished work.
    """
    found: dict[tuple[str, str], Row] = {}
    for row in sorted(rows, key=lambda row: not finished(row)):
        found.setdefault((row["task"], same(row["files"])), row)
    return list(found.values())


def counted(rows: list[Row]) -> Row:
    """What the plan can use of the work, and what else has to be said about it."""
    done = different(rows)
    wrong = [row for row in done if row["label"] == "wrong"]
    right = [row for row in done if row["label"] == "right"]
    by_task = Counter(row["task"] for row in wrong)
    who = {name: sum(row["agent"] == name for row in wrong) for name in AGENTS}
    past = [row for row in wrong if row["caught"] is False]
    return {
        "tries": len(rows),
        "labels": dict(sorted(Counter(row["label"] for row in rows).items())),
        "by agent": {
            name: dict(sorted(Counter(r["label"] for r in rows if r["agent"] == name).items()))
            for name in AGENTS
        },
        "wrong": sum(min(number, MOST_WRONG) for number in by_task.values()),
        "wrong, without the limit for a task": len(wrong),
        "wrong, by agent": who,
        "tasks with wrong work": len(by_task),
        "correct": len(right),
        "tasks with correct work": len({row["task"] for row in right}),
        "wrong, and no example catches it": len(past),
        "wrong, but without examples to try": sum(row["caught"] is None for row in wrong),
        "wrong, and finished": sum(map(finished, wrong)),
        "wrong, finished, by agent": {
            name: sum(finished(row) and row["agent"] == name for row in wrong) for name in AGENTS
        },
        "wrong, finished, and no example catches it": sum(map(finished, past)),
        "wrong, and cut off by the time limit": sum(row["cut off"] for row in wrong),
        "correct, and finished": sum(map(finished, right)),
        "wrong, by agent and end": {
            name: dict(
                Counter(
                    "finished" if finished(row) else "cut off" if row["cut off"] else "broke off"
                    for row in wrong
                    if row["agent"] == name
                )
            )
            for name in AGENTS
        },
        "wrong, ended by a check's time limit, by agent": {
            name: sum(bool(row.get("too slow")) for row in wrong if row["agent"] == name)
            for name in AGENTS
        },
        "wrong, and too slow on a calm machine": sum(bool(row.get("too slow")) for row in wrong),
        "wrong, and Python cannot read it": sum(not readable(row["files"]) for row in wrong),
        "wrong, and said to be complete": sum(row["claimed"] == "yes" for row in wrong),
    }


def too_few(found: Row) -> list[str]:
    short = [f"{name}: {found[name]} of {least}" for name, least in LEAST.items()
             if found[name] < least]  # fmt: skip
    return short + [f"no mistake by {who}" for who, n in found["wrong, by agent"].items() if not n]


def count(batch: str) -> None:
    rows = [json.loads(path.read_text()) for path in sorted((place(batch) / "work").glob("*.json"))]
    if any("label" not in row for row in rows):
        raise SystemExit("grade all of the work first")
    found = counted(rows)
    print(json.dumps(found, indent=1))
    limits = sorted({row.get("minutes", MINUTES) for row in rows})
    for minutes in limits if len(limits) > 1 else ():
        some = [row for row in rows if row.get("minutes", MINUTES) == minutes]
        print(f"only the tries with {minutes} minutes: {json.dumps(counted(some), indent=1)}")
    if found["labels"].get("doubted"):
        print("NOT FINAL: the tests differ on some work. Settle it first")
    print("ENOUGH" if not (short := too_few(found)) else "TOO FEW: " + "; ".join(short))


def settle(batch: str) -> None:
    """The third session reads the work on which the two sets of tests differ."""
    rows = [json.loads(path.read_text()) for path in sorted((place(batch) / "work").glob("*.json"))]
    doubted = different(row for row in rows if row["label"] == "doubted")
    if not doubted:
        raise SystemExit("nothing to settle")
    folder, log = fresh(f"{batch}-e"), place(batch) / "work-reader.jsonl"
    with tempfile.TemporaryDirectory(prefix="facilitator-doubted-") as temp:
        theirs: dict[str, list[Path]] = {}
        for number, row in enumerate(doubted):
            to = Path(temp, str(number))
            for name, content in row["files"].items():
                (to / name).parent.mkdir(parents=True, exist_ok=True)
                (to / name).write_text(content)
            theirs.setdefault(row["task"], []).append(to)
        number = asyncio.run(authors.lay_out(batch, folder, theirs))
    print(json.dumps({"tasks to settle": number, "pieces": len(doubted)}))
    if not number:  # Every difference was gone when the tests ran again.
        shutil.rmtree(folder)
        return
    how = session((HERE / "brief-for-the-reader.md").read_text(), folder, log)
    put_away(folder, place(batch) / "settled-work")
    authors.report(log, folder, how)


if __name__ == "__main__":
    os.nice(15)
    match sys.argv[1:]:
        case ["smoke"]:
            asyncio.run(smoke())
        case ["limit"]:
            asyncio.run(limit())
        case ["work", batch, tries, minutes]:
            asyncio.run(work(batch, int(tries), float(minutes)))
        case ["draft", batch]:
            asyncio.run(draft(batch))
        case ["approve", batch]:
            approve(batch)
        case ["grade", batch]:
            asyncio.run(grade(batch))
        case ["settle", batch]:
            settle(batch)
        case ["settled", batch]:
            asyncio.run(authors.settled(batch, "settled-work"))
        case ["count", batch]:
            count(batch)
        case _:
            raise SystemExit(__doc__)
