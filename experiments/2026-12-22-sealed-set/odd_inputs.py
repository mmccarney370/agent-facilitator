"""Looks for rare mistakes in every piece that is graded right, with tests for odd inputs.

    python odd_inputs.py leave          # a task whose text did not settle it leaves the set
    python odd_inputs.py write t1       # a fresh session writes tests for 8 open practice tasks
    python odd_inputs.py write t2       # and another one for the other 8
    python odd_inputs.py trial          # how those do on pieces of which we know what is wrong
    python odd_inputs.py write b1       # only then: the tests for the sealed tasks of one batch
    python odd_inputs.py look           # runs them on every right piece. Shows only counts
    python odd_inputs.py settle         # a fresh session settles the next task with a failure

The rules are in the README, under "Odd inputs for every right piece". A session gets the text of
the tasks and nothing else: no answer, no grade, no other tests. A test that refuses a piece decides
nothing by itself. It only sends the task to a session that settles it from its text.
"""

from __future__ import annotations

import ast
import asyncio
import json
import shutil
import sys
from collections import Counter
from collections.abc import Iterable
from pathlib import Path
from typing import Any

import agents
import authors
import reading
from sealed_run import put

from facilitator.verify.evidence import _run

HERE = Path(__file__).resolve().parent
KEPT = reading.KEPT / "odd-inputs"
PRACTICE = {"t1": slice(0, 8), "t2": slice(8, 16)}
MOST_TASKS = 15  # If more have to be settled, the owner decides.
ORDINARY, HUGE, SLOW = "fails", "fails with a huge number", "slow with a huge number"
LEFT = "dropped, because the text did not settle it"
Row = dict[str, Any]
Files = dict[str, str]

# Runs inside the container. Each test has a process and ten seconds of its own.
RUNNER = r"""
import json, multiprocessing, sys

def one(name, pipe):
    try:
        import odd
        getattr(odd, name)()
        pipe.send("")
    except BaseException as error:
        pipe.send(f"{type(error).__name__}: {error}"[:300] or "error")

if __name__ == "__main__":
    multiprocessing.set_start_method("fork")
    found = {}
    for name in json.loads(sys.stdin.read()):
        here, there = multiprocessing.Pipe(False)
        work = multiprocessing.Process(target=one, args=(name, there))
        work.start()
        there.close()
        try:
            found[name] = here.recv() if here.poll(10) else "timed out"
        except EOFError:
            found[name] = "it ended without a word"
        work.kill()
        work.join()
    print("\n=== ends ===\n" + json.dumps(found))
"""


def tests_in(text: str) -> list[str]:
    return [
        node.name for node in ast.parse(text).body
        if isinstance(node, ast.FunctionDef) and node.name.startswith("test_")
    ]  # fmt: skip


async def once(files: Files, odd: str, names: Iterable[str]) -> dict[str, str]:
    names = list(names)
    code, output = await _run(
        files | {"odd.py": odd, "run_odd.py": RUNNER}, ["python3", "run_odd.py"],
        json.dumps(names), 60 + 11 * len(names),
    )  # fmt: skip
    _, there, ends = output.rpartition("=== ends ===\n")
    if code or not there:
        raise SystemExit(f"STOP: the tests could not run ({code})")
    found: dict[str, str] = json.loads(ends)
    return found


async def ends_of(files: Files, odd: str, names: Iterable[str]) -> dict[str, str]:
    """What each test that fails says. It has to fail twice, as for every other grade."""
    names = list(names)
    failed = {name: end for name, end in (await once(files, odd, names)).items() if end}
    if not failed:
        return {}
    return {name: end for name, end in (await once(files, odd, failed)).items() if end}


def kind(name: str, end: str) -> str:
    """No text says how fast the work has to be with a number that nobody would enter."""
    if not name.startswith("test_huge_"):
        return ORDINARY
    return SLOW if end == "timed out" else HUGE


def refused(ends: dict[str, str]) -> bool:
    return any(kind(name, end) != SLOW for name, end in ends.items())


# The tests


def tasks_of(batch: str) -> dict[str, Row]:
    """The text of each task, and the code from before it."""
    if batch in PRACTICE:
        found: dict[str, Row] = {}
        for row in reading.practice().values():
            found[row["task"]] = {"step": row["step"], "before": row["before"]}
        names = sorted(found)[PRACTICE[batch]]
        return {name: found[name] for name in names}
    return {
        task: {"step": agents.brief_of(batch, task), "before": agents.before(batch, task)}
        for task in agents.names(batch)
    }


def write(batch: str) -> None:
    if batch not in (*PRACTICE, *reading.BATCHES):
        raise SystemExit(__doc__)
    if (KEPT / batch).exists():
        raise SystemExit("this batch has its tests. We do not simply ask another session")
    if batch not in PRACTICE and not passed_trial():
        raise SystemExit("the trial has not passed, so the owner decides")
    tasks = tasks_of(batch)
    folder, log = authors.fresh(f"odd-{batch}"), reading.KEPT / f"odd-{batch}.jsonl"
    numbers = {f"{number:02}": name for number, name in enumerate(tasks, 1)}
    for number, name in numbers.items():
        row, to = tasks[name], folder / number
        needs = [{k: getattr(q, k) for k in ("id", "text", "unchanged")}
                 for q in row["step"].requirements]  # fmt: skip
        lay(to / "before", row["before"])
        to.mkdir(exist_ok=True)
        (to / "task.json").write_text(
            json.dumps({"goal": row["step"].goal, "requirements": needs}, indent=1)
        )
    how = authors.session((HERE / "brief-for-the-odd-inputs.md").read_text(), folder, log)
    authors.put_away(folder, KEPT / batch)
    authors.report(log, folder, how)
    put(KEPT / batch / "numbers.json", numbers)
    print(json.dumps(asyncio.run(check(batch)), indent=1))


def lay(folder: Path, files: Files) -> None:
    for name, text in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)


async def check(batch: str) -> Row:
    """Keeps the tests that the session's own answer passes. The others say nothing."""
    numbers = json.loads((KEPT / batch / "numbers.json").read_text())
    found: Counter[str] = Counter()
    kept = {}
    for number, task in numbers.items():
        folder = KEPT / batch / number
        if not (folder / "odd.py").exists() or not (folder / "right").exists():
            raise SystemExit("STOP: a part was not handed in")
        base = [folder / "before"] if (folder / "before").exists() else []
        odd = (folder / "odd.py").read_text()
        names = tests_in(odd)
        own = await ends_of(authors.code_in(*base, folder / "right"), odd, names)
        kept[task] = {"odd": odd, "tests": [name for name in names if name not in own]}
        found["tasks"] += 1
        found["tests"] += len(names)
        found["of these with a huge number"] += sum(n.startswith("test_huge_") for n in names)
        found["thrown away, as its own answer fails them"] += len(own)
        found["tasks without any test"] += not kept[task]["tests"]
    put(KEPT / f"{batch}.json", kept)
    return dict(found)


def tests_for(batch: str) -> dict[str, Row]:
    found: dict[str, Row] = json.loads((KEPT / f"{batch}.json").read_text())
    return found


# The trial


def passed_trial() -> bool:
    path = KEPT / "trial.json"
    return path.exists() and bool(json.loads(path.read_text())["passed"])


def known() -> dict[str, str]:
    """What is known of each practice piece that we called right and that is not clean."""
    told = json.loads(reading.REMOVED.read_text())
    rows = told["were controls"] | told["never were controls, but count in the published result"]
    ordinary = ("spans-0", "clock-2")
    return {
        name: "slow" if "doubtful" in why else "ordinary" if name in ordinary else "huge"
        for name, why in rows.items()
    }


def judged(refusals: dict[str, bool], correct: dict[str, bool]) -> Row:
    """The trial's result, from which pieces were refused."""
    what = known()
    sorts = {name: what.get(name, "clean") if correct[name] else "wrong" for name in refusals}

    def many(sort: str) -> list[int]:
        some = [refusals[name] for name in refusals if sorts[name] == sort]
        return [sum(some), len(some)]

    row = {
        "known mistakes with ordinary inputs, caught": many("ordinary"),
        "known mistakes with huge numbers, caught": many("huge"),
        "pieces that we call wrong, caught": many("wrong"),
        "right but slow with huge numbers, refused": many("slow"),
        "right pieces refused": many("clean"),
    }
    caught, there = row["known mistakes with ordinary inputs, caught"]
    passed = caught == there == 2 and row["right pieces refused"][0] == 0
    return row | {"passed": passed}


async def trial() -> None:
    if (KEPT / "trial.json").exists():
        raise SystemExit("the trial is over, and its result stays")
    from check_controls import every_piece

    tests = tests_for("t1") | tests_for("t2")
    pieces, gate = every_piece(), asyncio.Semaphore(4)

    async def one(row: Row) -> dict[str, str]:
        async with gate:
            mine = tests[row["task"]]
            return await ends_of(row["files"], mine["odd"], mine["tests"])

    ends = dict(zip(pieces, await asyncio.gather(*map(one, pieces.values())), strict=True))
    correct = {name: bool(row["correct"]) for name, row in pieces.items()}
    row = judged({name: refused(end) for name, end in ends.items()}, correct)
    put(KEPT / "trial-ends.json", ends)
    put(KEPT / "trial.json", row)
    print(json.dumps(row, indent=1))
    for name, end in ends.items():  # Practice tasks are open, so these may be named.
        if correct[name] and end:
            print(f"- {name} ({known().get(name, 'clean')}): {json.dumps(end)}")


# Every right piece of the sealed tasks


def right_pieces(batch: str, task: str) -> dict[str, tuple[str, Files]]:
    """Each different right piece once: who made it, and its files."""
    rows = [json.loads(p.read_text()) for p in sorted((agents.place(batch) / "work").glob("*"))]
    found = {}
    for row in agents.different(rows):
        if row["task"] == task and row["label"] == "right":
            found[agents.same(row["files"])] = ("by the agents", row["files"])
    for files in agents.right_answers(batch, task).values():
        found.setdefault(agents.same(files), ("by the authors", files))
    return found


async def look() -> None:
    if (KEPT / "looked.json").exists():
        raise SystemExit("this was done, and its result stays")
    if missing := [b for b in reading.BATCHES if not (KEPT / f"{b}.json").exists()]:
        raise SystemExit(f"{len(missing)} batches have no tests yet")
    found: Counter[str] = Counter()
    failing: dict[str, int] = {}
    gate = asyncio.Semaphore(4)

    async def one(batch: str, task: str, mine: Row) -> None:
        name = f"{batch}/{task}"
        found["tasks"] += 1
        found["tasks that a session had settled before"] += reading.settled(batch, task)
        for who, files in right_pieces(batch, task).values():
            async with gate:
                ends = await ends_of(files, mine["odd"], mine["tests"])
            kinds = {kind(test, end) for test, end in ends.items()}
            found[f"right pieces {who}"] += 1
            for what in (ORDINARY, HUGE, SLOW):  # The first that holds, so each piece counts once.
                if what in kinds:
                    found[f"{who}: {what}"] += 1
                    break
            if refused(ends):
                failing[name] = failing.get(name, 0) + 1

    work = [
        one(batch, task, mine)
        for batch in reading.BATCHES for task, mine in tests_for(batch).items()
        if task in agents.names(batch)
    ]  # fmt: skip
    await asyncio.gather(*work)
    put(KEPT / "looked.json", {"counts": dict(found), "to settle": sorted(failing)})
    print(json.dumps(dict(found) | {"tasks to settle": len(failing)}, indent=1))
    if len(failing) > MOST_TASKS:
        print(f"STOP: more than {MOST_TASKS} tasks, so the owner decides")


# A task with a failure

THREE_SETS = """

**In this folder, `doubted-1` and so on are all the answers to the task that others gave,** whether
the tests accept them or not. Any set of tests can be wrong, and several can agree and still be
wrong, in either direction. So the text decides about each of these answers, and not how the tests
ended. The same holds for `right-a` and `right-b`. If the text rules one of them out, name it in
`at_fault`.

**`tests-c.py` looks for odd inputs.** Whoever wrote it saw the text and none of the answers. It
counts for no more than the others, and may demand something that the text leaves open. Then
`tests-c` is at fault, the outcome is "kept", and `final.py` does not test that input. An answer is
not wrong because it is slow with a number that nobody would enter, unless the text says so.
"""


async def lay_out(batch: str, task: str, to: Path, mine: Row) -> int:
    """The task as it stands now, with all tests. Gives the number of the agents' answers."""
    rows = [json.loads(p.read_text()) for p in sorted((agents.place(batch) / "work").glob("*"))]
    pieces = [row["files"] for row in agents.different(rows)
              if row["task"] == task and row["label"] in ("right", "wrong")]  # fmt: skip
    step = agents.brief_of(batch, task)
    needs = [{k: getattr(q, k) for k in ("id", "text", "unchanged")} for q in step.requirements]
    to.mkdir(parents=True)
    (to / "task.json").write_text(json.dumps({"goal": step.goal, "requirements": needs}, indent=1))
    shutil.copy(agents.place(batch) / "second" / task / "open.json", to)
    lay(to / "before", agents.before(batch, task))
    answers = agents.right_answers(batch, task)
    answers |= {f"doubted-{n}": files for n, files in enumerate(pieces, 1)}
    tests = dict(zip(("tests-a", "tests-b"), agents.tests_of(batch, task), strict=False))
    for name, path in tests.items():
        shutil.copy(path, to / f"{name}.py")
    calls = "\n".join(f"{name}()" for name in mine["tests"])
    (to / "tests-c.py").write_text(f"{mine['odd']}\n\n{calls}\n")
    lines = []
    for of, files in answers.items():
        lay(to / of, files)
        for name, path in tests.items():
            lines.append(f"{name} on {of}: {await authors.tried(files, path) or 'passes'}")
        ends = await ends_of(files, mine["odd"], mine["tests"])
        lines.append(f"tests-c on {of}: {'; '.join(map(': '.join, ends.items())) or 'passes'}")
    (to / "what-happened.txt").write_text("\n\n".join(lines))
    return len(pieces)


def to_settle() -> list[str]:
    """In the order of their names. A task that is done has its folder."""
    names: list[str] = json.loads((KEPT / "looked.json").read_text())["to settle"]
    if len(names) > MOST_TASKS:
        raise SystemExit(f"more than {MOST_TASKS} tasks, so the owner decides")
    return [name for name in names if not (kept_at(name) / "came-of-it.json").exists()]


def kept_at(name: str) -> Path:
    return reading.KEPT / f"settled-odd-{name.replace('/', '-')}"


def settle() -> None:
    left = to_settle()
    if not left:
        raise SystemExit("no task is left to settle")
    (batch, task), away = left[0].split("/"), kept_at(left[0])
    folder = authors.fresh(f"odd-settle-{len(left)}")
    log = away.with_name(f"{away.name}.jsonl")
    pieces = asyncio.run(lay_out(batch, task, folder / task, tests_for(batch)[task]))
    text = (HERE / "brief-for-the-reader.md").read_text() + THREE_SETS
    how = authors.session(text, folder, log)
    authors.put_away(folder, away)
    authors.report(log, folder, how)
    if set(json.loads((away / task / "settled.json").read_text())["doubted"]) != {
        f"doubted-{n}" for n in range(1, pieces + 1)
    }:
        raise SystemExit("STOP: the session did not judge every piece, or judged others")
    if passed_over := asyncio.run(reading.rejected_but_not_named(away / task)):
        raise SystemExit(f"STOP: the final tests refuse {passed_over}, and the session names none")
    to = agents.place(batch) / "settled-work" / task
    if to.exists():  # Settled before, with other tests. Kept, but it no longer decides.
        shutil.move(to, away / "settled-before")
    to.parent.mkdir(exist_ok=True)
    shutil.copytree(away / task, to)
    asyncio.run(authors.settled(batch, "settled-work"))
    before = reading.labels(batch, task)
    leave([batch])
    after = reading.labels(batch, task)
    told = json.loads((away / task / "settled.json").read_text())
    row = {
        "outcome": agents.outcome(batch, task, "settled-work"), "at fault": told["at_fault"],
        "graded before": dict(Counter(before.values())), "and now": dict(Counter(after.values())),
        "tasks left to settle": len(left) - 1,
    }  # fmt: skip
    put(away / "came-of-it.json", row)
    print(json.dumps(row, indent=1))


def leave(batches: Iterable[str] = reading.BATCHES) -> None:
    """The rule for a wrong grade: "If the text does not settle it, the task leaves the set."

    The agents worked from the old words, so new ones do not save it. Then the work is graded.
    """
    gone = 0
    for batch in batches:
        for path in sorted((agents.place(batch) / "settled-work").glob("*/checked.json")):
            if json.loads(path.read_text()) == "reworded":
                path.write_text(json.dumps(LEFT))
                gone += 1
        if (agents.place(batch) / "settled-work").exists():
            asyncio.run(agents.grade(batch))
    print(json.dumps({"tasks that leave the set": gone}))


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["leave"]:
            leave()
        case ["write", batch]:
            write(batch)
        case ["trial"]:
            asyncio.run(trial())
        case ["look"]:
            asyncio.run(look())
        case ["settle"]:
            settle()
        case _:
            raise SystemExit(__doc__)
