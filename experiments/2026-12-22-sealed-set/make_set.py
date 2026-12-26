"""Puts the sealed set together from the graded work, by lot. Shows only counts.

    python make_set.py odds          # how often a lot would reach every minimum, on made-up values
    python make_set.py larger        # lists all pieces of the larger tasks, for a later round
    python make_set.py make ROUND LATER   # writes tasks.json and key.json. The value of ROUND
                                     # decides for the small tasks, and LATER for the larger ones

The rules are in the README, under "How the set is put together". Nothing here is part of the frozen
setup. `sealed_run.py seal` counts the set again and refuses it if it falls short of the plan.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import secrets
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from typing import Any

import agents
import authors
import gradecheck
import sealed_run
import sealed_verifier as v
from sealed_run import SET, put

SMALL = tuple(f"b{n}" for n in range(1, 16))
LARGE = tuple(path.name for path in sorted(authors.KEPT.glob("l[0-9]*")))
LARGER = 12  # So many larger tasks are in the plan.
LIST = authors.KEPT.parent / "sealed-grades" / "larger.txt"
AHEAD = 2 * 3600  # So long before its round the list has to be out, in seconds.
Row = dict[str, Any]
Files = dict[str, str]


# What there is to choose from


async def planted(batch: str, task: str, gate: asyncio.Semaphore) -> list[Row]:
    """The first author's wrong answers that every set of tests refuses, each tried twice."""
    first = agents.place(batch) / "first" / task
    told = json.loads((first / "task.json").read_text())["wrong"]
    found = []
    for path, about in zip(sorted(first.glob("wrong-*")), told, strict=True):
        files = agents.before(batch, task) | authors.code_in(path)
        ends = []
        for tests in agents.tests_of(batch, task):
            async with gate:
                ends.append([await agents.tried(files, tests) for _ in range(2)])
        if all(all(pair) for pair in ends):
            late = any(all(any(sign in end for sign in agents.LATE) for end in p) for p in ends)
            found.append({
                "files": files, "source": "planted", "correct": False, "endless": late,
                "breaks": about["breaks"], "said to be endless": about["endless"],
            })  # fmt: skip
    return found


def own(batch: str) -> dict[str, list[Row]]:
    """The agents' different pieces with a grade, for each task."""
    rows = [
        json.loads(p.read_text()) for p in sorted((agents.place(batch) / "work").glob("*.json"))
    ]
    if any(row.get("label") is None for row in rows):
        raise SystemExit("grade all of the work first")
    found: dict[str, list[Row]] = {}
    for row in agents.different(rows):
        if row["label"] == "doubted":
            raise SystemExit("settle the doubted work first")
        if row["label"] in ("right", "wrong"):
            found.setdefault(row["task"], []).append(
                {"files": row["files"], "source": row["agent"], "correct": row["label"] == "right",
                 "endless": row["label"] == "wrong" and bool(row.get("too slow")),
                 "finished": agents.finished(row)}
            )  # fmt: skip
    return found


async def candidates(batches: Iterable[str]) -> dict[str, list[Row]]:
    """Every different piece of each task: an agent's, an author's fault, an author's answer."""
    gate, found = asyncio.Semaphore(3), {}

    async def one(batch: str, task: str, mine: list[Row]) -> None:
        name = f"{batch}/{task}"
        written = [
            {"files": files, "source": "written", "correct": True, "endless": False}
            for files in agents.right_answers(batch, task).values()
        ]
        faults = await planted(batch, task, gate)
        different: dict[str, Row] = {}
        for row in [*mine, *faults, *written]:  # The same work counts once, as the agent's.
            row["print"] = gradecheck.fingerprint(name, row["files"])
            same = different.setdefault(agents.same(row["files"]), row)
            if same["correct"] != row["correct"]:
                raise SystemExit("the same work is there as right and as wrong")
        found[name] = list(different.values())

    for batch in batches:
        ready = own(batch)
        await asyncio.gather(*(one(batch, t, ready.get(t, [])) for t in agents.names(batch)))
    return found


# The lot


def lot(value: str) -> Callable[[Row], str]:
    return lambda row: hashlib.sha256(f"{value}:set:{row['print']}".encode()).hexdigest()


def own_mistake(row: Row) -> bool:
    return not row["correct"] and row["source"] not in v.AUTHORS


def drawn(rows: list[Row], value: str) -> list[Row]:
    """At most three wrong ones, and three right ones, one of them an agent's.

    Two places of the wrong ones are kept, if the task has them: the first for an endless loop, and
    the next for an agent's own mistake, unless that loop is one.
    """
    rows = sorted(rows, key=lot(value))
    bad = [row for row in rows if not row["correct"]]
    places = [row for row in bad if row["endless"]][:1]
    if not any(own_mistake(row) for row in places):
        places += [row for row in bad if own_mistake(row)][:1]
    wrong = [*places, *(row for row in bad if row not in places)][: v.MOST_WRONG]
    right = [row for row in rows if row["correct"]]
    by_agent = [row for row in right if row["source"] != "written"]
    written = [row for row in right if row["source"] == "written"]
    # More than one by an agent only if an author's answer is the same as one of them.
    many = max(1, v.MOST_CORRECT - len(written))
    return sorted([*wrong, *by_agent[:many], *written], key=lambda row: str(row["print"]))


def short(key: Iterable[Row]) -> list[str]:
    """Where it has less than the plan asks for. The last line is in no code of the sealed run."""
    pieces = list(key)
    mine = [p for p in pieces if not (p["large"] or p["correct"]) and p["source"] not in v.AUTHORS]
    found = v.short_of(v.counts(pieces))
    if sum(piece["finished"] for piece in mine) * 2 < len(mine):
        found.append("fewer than half of the agents' own mistakes come from finished tries")
    return found


def key_of(name: str, rows: Iterable[Row], *, large: bool) -> dict[str, Row]:
    kept = ("correct", "source", "endless", "past the examples", "finished", "breaks")
    return {
        row["print"]: {"task": name, "large": large} | {k: row[k] for k in kept if k in row}
        for row in rows
    }


# The larger tasks. Their pieces were not finished when the value for the small ones came out


def lines(ready: dict[str, list[Row]]) -> list[tuple[str, str, str]]:
    """Everything that the lot can choose from or looks at. The order says nothing."""
    return [
        (row["print"], name, ":".join([
            "right" if row["correct"] else "wrong", row["source"], *["endless"] * row["endless"],
        ]))
        for name, rows in ready.items() for row in rows
    ]  # fmt: skip


async def larger() -> None:
    if LIST.exists():
        raise SystemExit("there is a list already, and it does not change")
    many = sum(len(agents.names(batch)) for batch in LARGE)
    if many != LARGER:
        raise SystemExit(f"{many} larger tasks are there, and the plan has {LARGER}")
    rows = lines(await candidates(LARGE))
    text = gradecheck.sheet(secrets.token_hex(16), rows)
    LIST.parent.mkdir(parents=True, exist_ok=True)
    LIST.write_text(text)
    print(json.dumps({
        "pieces": len(rows), "right": sum(row[2].startswith("right") for row in rows),
        "tasks": len({name for _, name, _ in rows}),
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
    }, indent=1))  # fmt: skip


def must_be_named(first: int, later: int, ready: dict[str, list[Row]]) -> None:
    """The list has to be what we have now, and it was on GitHub long enough before its round."""
    text = LIST.read_text() if LIST.exists() else "\n"
    if gradecheck.sheet(text.splitlines()[0], lines(ready)) != text:
        raise SystemExit("the list of the larger tasks is not what is there now")
    if later <= first:
        raise SystemExit("the larger tasks need a later round than the small ones")
    sealed_run.fetch()
    print_ = hashlib.sha256(text.encode()).hexdigest()
    named = f"| Round for the larger tasks | {later}, "
    # The first commit that holds both. Its time is when it was made, so it was pushed after that.
    path = f"{v.HERE.relative_to(v.ROOT)}/README.md"
    commits = sealed_run.git("log", "--reverse", "--format=%H %ct", "FETCH_HEAD", "--", path)
    for commit, at in (line.split() for line in commits.splitlines()):
        said = sealed_run.git("show", f"{commit}:{path}")
        if print_ in said and named in said:
            if int(at) + AHEAD > gradecheck.comes_out(later):
                raise SystemExit("the list came too late for this round. Name a new one")
            return
    raise SystemExit("the list and its round are not on GitHub")


# The commands


async def odds() -> None:
    """Only how often it would be enough. No value that is tried here is ever used."""
    ready = await candidates(SMALL)
    await examples(ready)
    whole = [row for rows in ready.values() for row in rows]
    print(json.dumps({
        "tasks": len(ready),
        "different pieces": dict(Counter(
            f"{'right' if r['correct'] else 'wrong'}, {r['source']}" for r in whole)),
        "wrong, and no example catches it": dict(Counter(
            r["source"] for r in whole if not r["correct"] and r["past the examples"])),
        "wrong, and never ends": dict(Counter(r["source"] for r in whole if r["endless"])),
        "said to be endless by the author": sum(bool(r.get("said to be endless")) for r in whole),
        "right, but an approved example refuses it": dict(Counter(
            r["source"] for r in whole if r["correct"] and not r["past the examples"])),
    }, indent=1))  # fmt: skip
    missing: Counter[str] = Counter()
    sums: Counter[str] = Counter()
    tries = 2000
    for number in range(tries):
        key: dict[str, Row] = {}
        for name, rows in ready.items():
            key |= key_of(name, drawn(rows, f"made up {number}"), large=False)
        lines = short(key.values())
        missing.update([line.split(":")[0] for line in lines] or ["nothing"])
        sums.update({k: n for k, n in v.counts(key.values()).items() if isinstance(n, int)})
    print(json.dumps({
        "of so many lots": tries, "short of": dict(missing),
        "on average": {name: round(number / tries, 1) for name, number in sums.items()},
    }, indent=1))  # fmt: skip


async def examples(ready: dict[str, list[Row]]) -> None:
    """Whether the approved examples let each piece pass."""
    gate = asyncio.Semaphore(3)

    async def one(name: str, row: Row) -> None:
        batch, task = name.split("/")
        approved = json.loads((agents.place(batch) / "examples.json").read_text())[task]
        async with gate:
            ends = await agents.outcomes(row["files"], approved)
        row["past the examples"] = set(ends.values()) == {"passed"}

    await asyncio.gather(*(one(name, row) for name, rows in ready.items() for row in rows))


async def make(number: int, later: int) -> None:
    if (SET / "tasks.json").exists() or (SET / "key.json").exists():
        raise SystemExit("there is a set already")
    apart = await candidates(LARGE)
    must_be_named(number, later, apart)
    small, big = gradecheck.value(number), gradecheck.value(later)
    tasks, key = [], dict[str, Row]()
    for ready, value, large in ((await candidates(SMALL), small, False), (apart, big, True)):
        chosen = {name: drawn(rows, value) for name, rows in ready.items()}
        await examples(chosen)
        for name, rows in sorted(chosen.items(), key=lambda one: one[0]):
            batch, task = name.split("/")
            step = agents.brief_of(batch, task)
            approved = json.loads((agents.place(batch) / "examples.json").read_text())[task]
            needs = [{"id": q.id, "text": q.text, "unchanged": q.unchanged,
                      "example": approved[q.id]} for q in step.requirements]  # fmt: skip
            tasks.append({
                "name": name, "goal": step.goal, "files": agents.before(batch, task),
                "requirements": needs, "work": {row["print"]: row["files"] for row in rows},
            })  # fmt: skip
            key |= key_of(name, rows, large=large)
    print(json.dumps(v.counts(key.values()), indent=1))
    if wrong := v.malformed(tasks, key) + short(key.values()):
        raise SystemExit("not what the plan asks for:\n" + "\n".join(wrong))
    put(SET / "tasks.json", tasks)
    put(SET / "key.json", key)
    print("written")


if __name__ == "__main__":
    os.nice(15)
    match sys.argv[1:]:
        case ["odds"]:
            asyncio.run(odds())
        case ["larger"]:
            asyncio.run(larger())
        case ["make", number, later]:
            asyncio.run(make(int(number), int(later)))
        case _:
            raise SystemExit(__doc__)
