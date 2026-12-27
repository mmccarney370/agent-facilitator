"""Has fresh sessions read some graded pieces, so that we know how far the grades can be trusted.

    python reading.py list              # writes the list of all graded pieces, prints its SHA-256
    python reading.py read 1 ROUND      # a reader gets the first 20 pieces and 10 controls
    python reading.py read 2 ROUND      # another one gets the disputed ones and 10 other controls
    python reading.py read 3 ROUND SECOND  # only after a wrong grade: 40 more, by the second round
    python reading.py read 4 ROUND      # and the disputed ones of those
    python reading.py read 5 ROUND SECOND  # 20 more that are graded right. Counted apart
    python reading.py read 6 ROUND SECOND  # and the disputed ones of those
    python reading.py result            # how the controls went, and how many grades are wrong
    python reading.py settle            # another one settles the next task with a wrong grade

The rules are in the README, under "A check of the grades". `gradecheck.py` draws the pieces, by a
public random value that did not exist when the list was published. The controls are pieces of the
open practice tasks. The reader is told neither a grade nor that there are controls. This prints
counts, and never a task, a piece or what the reader said about it.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import secrets
import shutil
import sys
import tempfile
from collections import Counter
from collections.abc import Collection, Iterable
from pathlib import Path
from typing import Any

import agents
import authors
import gradecheck
from sealed_run import put

HERE = Path(__file__).resolve().parent
OPEN = HERE.parent / "2026-12-21-second-solution"
KEPT = authors.KEPT.parent / "sealed-grades"
BATCHES = tuple(f"b{n}" for n in range(1, 16))
FIRST, MORE = 20, 40
# How many controls: a right grade and correct, a right grade and wrong, and so on.
CONTROLS = {("right", True): 3, ("right", False): 2, ("wrong", False): 3, ("wrong", True): 2}
CAUGHT, REJECTED, MOST_WRONG = 4, 1, 3
# The owner's check of 27 December 2026: only pieces graded right, and apart from the 60.
EXTRA, MOST_OF_EXTRA = 20, 2
READERS = range(1, 7)  # Each odd one reads what is drawn, and the next one what is disputed.
Row = dict[str, Any]
Files = dict[str, str]


# The graded pieces


def settled(batch: str, task: str) -> bool:
    return any(
        agents.outcome(batch, task, w) != "never settled" for w in ("settled", "settled-work")
    )


def graded(batches: Iterable[str] = BATCHES) -> dict[str, Row]:
    """All different pieces by the agents that both authors' tests agree on, by fingerprint."""
    found = {}
    for batch in batches:
        rows = [json.loads(p.read_text()) for p in sorted((agents.place(batch) / "work").glob("*"))]
        if any("label" not in row for row in rows):
            raise SystemExit("grade all of the work first")
        for row in agents.different(rows):
            if row["label"] == "doubted" and not settled(batch, row["task"]):
                raise SystemExit("settle the doubted work first")
            if row["label"] in ("right", "wrong") and not settled(batch, row["task"]):
                name = f"{batch}/{row['task']}"
                found[gradecheck.fingerprint(name, row["files"])] = {
                    "batch": batch, "task": row["task"], "name": name, "files": row["files"],
                    "correct": row["label"] == "right",
                }  # fmt: skip
    return found


def write_list() -> None:
    path = KEPT / "list.txt"
    if path.exists():
        raise SystemExit("there is a list already, and it does not change")
    rows = [
        (piece, row["name"], "right" if row["correct"] else "wrong")
        for piece, row in graded().items()
    ]
    text = gradecheck.sheet(secrets.token_hex(16), rows)
    KEPT.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    right = sum(grade == "right" for *_, grade in rows)
    print(json.dumps({
        "pieces": len(rows), "right": right, "wrong": len(rows) - right,
        "tasks": len({name for _, name, _ in rows}),
        "sha256": hashlib.sha256(text.encode()).hexdigest(),
    }, indent=1))  # fmt: skip


# The controls


def practice() -> dict[str, Row]:
    """The pieces of the open practice tasks, without the file that only those have."""
    sys.path.append(str(OPEN))
    from sixteen_tasks import TASKS

    tasks = {task.name: task for task in TASKS}

    def code(files: Files) -> Files:
        return {name: text for name, text in files.items() if name.endswith(".py")}

    return {
        row["id"]: {
            "task": row["task"], "correct": row["correct"], "files": code(row["after"]),
            "before": code(tasks[row["task"]].files), "step": tasks[row["task"]].step,
        }
        for row in json.loads((OPEN / "work.json").read_text())
    }  # fmt: skip


def controls(
    pieces: dict[str, Row], value: str, reader: int, used: Collection[str] = ()
) -> dict[str, str]:
    """Ten of them with the grade that we give each: "right" if it is true, else "wrong"."""

    def place(name: str) -> str:
        return hashlib.sha256(f"{value}:{reader}:{name}".encode()).hexdigest()

    left, found, tasks = dict(CONTROLS), dict[str, str](), set[str]()
    for name in sorted(pieces, key=place):
        row = pieces[name]
        for grade in ("right", "wrong"):
            kind = grade, row["correct"]
            if left[kind] and row["task"] not in tasks and name not in used:
                left[kind] -= 1
                found[name] = grade
                tasks.add(row["task"])
                break
    if any(left.values()):
        raise ValueError("there are too few controls")
    return found


# One reader


def folder_of(reader: int) -> Path:
    return KEPT / f"reader-{reader}"


def said(reader: int) -> Row:
    found: Row = json.loads((folder_of(reader) / "said.json").read_text())
    return found


def pieces_for(reader: int, first: str, second: str | None) -> list[str]:
    """Which graded pieces this reader gets."""
    text = (KEPT / "list.txt").read_text()
    twenty = gradecheck.draw(text, first, FIRST)
    match reader:
        case 1:
            return twenty
        case 3 if second:
            tasks = {line.split()[0]: line.split()[1] for line in text.splitlines()[1:]}
            return gradecheck.draw(text, second, MORE, {tasks[one] for one in twenty})
        case 5 if second:
            head, *rows = text.splitlines()
            right = "\n".join([head, *(row for row in rows if row.split()[2] == "right")])
            tasks = {row.split()[0]: row.split()[1] for row in rows}
            forty = gradecheck.draw(text, second, MORE, {tasks[one] for one in twenty})
            read_already = {tasks[one] for one in (*twenty, *forty)}
            return gradecheck.draw(right, f"{second}:right", EXTRA, read_already)
        case 2 | 4 | 6:
            return disputed(reader - 1)
    raise SystemExit(__doc__)


def disputed(reader: int) -> list[str]:
    return [piece for piece, row in said(reader)["pieces"].items() if not row["agrees"]]


def lay_out(folder: Path, shown: list[tuple[str, Row]]) -> dict[str, str]:
    """A numbered folder for each piece. Says which number is which."""
    numbers = {}
    for number, (name, row) in enumerate(shown, 1):
        to = folder / f"{number:02}"
        rows = [{k: getattr(q, k) for k in ("id", "text", "unchanged")}
                for q in row["step"].requirements]  # fmt: skip
        to.mkdir()
        (to / "task.json").write_text(
            json.dumps({"goal": row["step"].goal, "requirements": rows}, indent=1)
        )
        for inside, files in (("before", row["before"]), ("work", row["files"])):
            for path, text in files.items():
                (to / inside / path).parent.mkdir(parents=True, exist_ok=True)
                (to / inside / path).write_text(text)
        numbers[f"{number:02}"] = name
    return numbers


def judged(verdicts: Row, numbers: dict[str, str]) -> dict[str, bool]:
    """Whether the reader calls each piece right. Refuses what is not complete."""
    verdicts = {number.zfill(2): row for number, row in verdicts.items()}
    if set(verdicts) != set(numbers):
        raise SystemExit("the reader did not judge every piece, or judged others")
    if bad := [n for n, row in verdicts.items() if row.get("verdict") not in ("right", "wrong")]:
        raise SystemExit(f"{len(bad)} verdicts are neither right nor wrong")
    return {name: verdicts[number]["verdict"] == "right" for number, name in numbers.items()}


def outcome(calls: dict[str, bool], ours: dict[str, Row], given: dict[str, str]) -> Row:
    """Compares a reader with the grades. For a control this is the grade that we gave it."""
    truth = practice()
    caught = sum(calls[n] == truth[n]["correct"] for n, g in given.items() if g == "wrong")
    refused = sum(calls[n] != truth[n]["correct"] for n, g in given.items() if g == "right")
    return {
        "controls": given, "wrong grades caught": caught, "right grades rejected": refused,
        "passed": caught >= CAUGHT and refused <= REJECTED,
        "pieces": {n: {"agrees": calls[n] == row["correct"]} for n, row in ours.items()},
    }  # fmt: skip


def read(reader: int, first_round: int, second_round: int | None = None) -> None:
    if folder_of(reader).exists():
        raise SystemExit("this reader has read already. We do not simply ask another one")
    for earlier in range(1, reader):
        if folder_of(earlier).exists() and not said(earlier)["passed"]:
            raise SystemExit("a reader failed the controls, so the owner decides")
    first = gradecheck.value(first_round)
    second = gradecheck.value(second_round) if second_round else None
    all_of_them = graded()
    ours = {}
    for piece in pieces_for(reader, first, second):
        row = all_of_them[piece]
        ours[piece] = row | {
            "step": agents.brief_of(row["batch"], row["task"]),
            "before": agents.before(row["batch"], row["task"]),
        }
    if not ours:
        raise SystemExit("nothing is disputed, so there is nothing to read")
    if reader in (5, 6):  # The first value is known already, so nothing here may follow it.
        if not second:
            raise SystemExit(__doc__)
        first = second
    used = [name for n in range(1, reader) if folder_of(n).exists() for name in said(n)["controls"]]
    given = controls(practice(), first, reader, used)
    shown = ours | {name: practice()[name] for name in given}
    order = sorted(
        shown, key=lambda name: hashlib.sha256(f"{first}:{reader}:order:{name}".encode()).digest()
    )
    folder = authors.fresh(f"grades-{reader}")
    log = KEPT / f"reader-{reader}.jsonl"
    numbers = lay_out(folder, [(name, shown[name]) for name in order])
    how = authors.session((HERE / "brief-for-the-grade-reader.md").read_text(), folder, log)
    authors.put_away(folder, folder_of(reader))
    authors.report(log, folder, how)
    put(folder_of(reader) / "numbers.json", numbers)
    calls = judged(json.loads((folder_of(reader) / "verdicts.json").read_text()), numbers)
    put(folder_of(reader) / "said.json", outcome(calls, ours, given))
    show(reader)


def show(reader: int) -> None:
    row = said(reader)
    print(json.dumps({
        "reader": reader, "wrong grades caught, of 5": row["wrong grades caught"],
        "right grades rejected, of 5": row["right grades rejected"], "passed": row["passed"],
        "pieces": len(row["pieces"]), "disputed": len(disputed(reader)),
    }, indent=1))  # fmt: skip


def wrong_grades(readers: Iterable[int] = (1, 3)) -> tuple[int, list[str]]:
    """How many pieces were read, and those that two sessions rejected."""
    many, wrong = 0, []
    for reader in readers:
        if folder_of(reader).exists():
            many += len(said(reader)["pieces"])
            if disputed(reader):
                wrong += disputed(reader + 1)
    return many, wrong


def by_grade() -> dict[str, tuple[int, int]]:
    """Of the right grades and of the wrong ones, in both checks: how many were read, and failed."""
    grades = {
        line.split()[0]: line.split()[2]
        for line in (KEPT / "list.txt").read_text().splitlines()[1:]
    }
    read = [one for n in (1, 3, 5) if folder_of(n).exists() for one in said(n)["pieces"]]
    failed = wrong_grades((1, 3, 5))[1]

    def many(some: list[str], grade: str) -> int:
        return sum(grades[one] == grade for one in some)

    return {grade: (many(read, grade), many(failed, grade)) for grade in ("right", "wrong")}


# A task with a wrong grade

# Added to the brief for the reader who settles, who otherwise gets what the tests disagree on.
BOTH_MAY_BE_WRONG = """

**In this folder, `doubted-1` and so on are all the answers to the task that others gave,** whether
the two sets of tests accept them or not. Both sets can agree and still be wrong, in either
direction. So the text decides about each of these answers, and not how the tests ended.
"""


def settle() -> None:
    """A fresh session settles the next task with a wrong grade, from its text and for all pieces.

    It is told that both sets of tests may be wrong, and not which piece the readers rejected, nor
    why. Then code checks what it handed in, and grades the pieces with its tests. The published
    list stays as it is.
    """
    if not all(said(n)["passed"] for n in READERS if folder_of(n).exists()):
        raise SystemExit("a reader failed the controls, so the owner decides")
    rows, (_, wrong) = graded(), wrong_grades((1, 3, 5))
    left = sorted({(rows[one]["batch"], rows[one]["task"]) for one in wrong if one in rows})
    if not left:
        raise SystemExit("no task with a wrong grade is left to settle")
    batch, task = left[0]
    folder, log = authors.fresh(f"settle-{len(left)}"), KEPT / f"settled-{batch}-{task}.jsonl"
    pieces = [row["files"] for row in rows.values() if (row["batch"], row["task"]) == left[0]]
    with tempfile.TemporaryDirectory(prefix="facilitator-graded-") as temp:
        for number, files in enumerate(pieces):
            for name, content in files.items():
                path = Path(temp, str(number), name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content)
        theirs = {task: [Path(temp, str(number)) for number in range(len(pieces))]}
        asyncio.run(authors.lay_out(batch, folder, theirs, every=True))
    text = (HERE / "brief-for-the-reader.md").read_text() + BOTH_MAY_BE_WRONG
    how = authors.session(text, folder, log)
    away = KEPT / f"settled-{batch}-{task}"
    authors.put_away(folder, away)
    authors.report(log, folder, how)
    if set(json.loads((away / task / "settled.json").read_text())["doubted"]) != {
        f"doubted-{n}" for n in range(1, len(pieces) + 1)
    }:
        raise SystemExit("STOP: the session did not judge every piece, or judged others")
    to = agents.place(batch) / "settled-work" / task
    to.parent.mkdir(exist_ok=True)
    shutil.copytree(away / task, to)
    asyncio.run(authors.settled(batch, "settled-work"))
    before = labels(batch, task)
    asyncio.run(agents.grade(batch))
    after = labels(batch, task)
    row = {
        "outcome": agents.outcome(batch, task, "settled-work"), "tries": len(before),
        "graded before": dict(Counter(before.values())), "and now": dict(Counter(after.values())),
        "grades that changed": sum(before[name] != after[name] for name in before),
        "tasks left to settle": len(left) - 1,
    }  # fmt: skip
    put(away / "came-of-it.json", row)
    print(json.dumps(row, indent=1))


def labels(batch: str, task: str) -> dict[str, str]:
    rows = {p.name: json.loads(p.read_text()) for p in (agents.place(batch) / "work").glob("*")}
    return {name: row["label"] for name, row in rows.items() if row["task"] == task}


def result() -> None:
    readers = [n for n in READERS if folder_of(n).exists()]
    for reader in readers:
        show(reader)
    if not all(said(reader)["passed"] for reader in readers):
        raise SystemExit("STOP: a reader failed the controls. The owner decides")
    for reader in (1, 3, 5):
        if reader in readers and disputed(reader) and reader + 1 not in readers:
            raise SystemExit(f"next: reader {reader + 1} reads the disputed ones")
    many, wrong = wrong_grades((5,))
    if many:
        print(json.dumps({"apart, read and graded right": many, "wrong grades": len(wrong)}))
    if len(wrong) > MOST_OF_EXTRA:
        raise SystemExit("STOP: too many of the right grades are wrong. The owner decides")
    for grade, (read, failed) in by_grade().items():
        print(json.dumps({f"graded {grade}, read in all": read, "wrong grades": failed}))
    many, wrong = wrong_grades()
    print(json.dumps({"read": many, "wrong grades": len(wrong)}))
    if many == FIRST and wrong:
        raise SystemExit("next: 40 more, by the second round")
    if len(wrong) > MOST_WRONG:
        raise SystemExit("STOP: too many grades are wrong. The owner decides")
    print("the grades can be used" + (", once these tasks are settled" if wrong else ""))


if __name__ == "__main__":
    os.nice(15)
    match sys.argv[1:]:
        case ["list"]:
            write_list()
        case ["read", reader, first]:
            read(int(reader), int(first))
        case ["read", "3" | "5" | "6" as reader, first, second]:
            read(int(reader), int(first), int(second))
        case ["result"]:
            result()
        case ["settle"]:
            settle()
        case _:
            raise SystemExit(__doc__)
