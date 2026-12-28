"""Has fresh sessions read some graded pieces, so that we know how far the grades can be trusted.

    python reading.py list              # writes the list of all graded pieces, prints its SHA-256
    python reading.py read 1 ROUND      # a reader gets the first 20 pieces and 10 controls
    python reading.py read 2 ROUND      # another one gets the disputed ones and 10 other controls
    python reading.py read 3 ROUND SECOND  # only after a wrong grade: 40 more, by the second round
    python reading.py read 4 ROUND      # and the disputed ones of those
    python reading.py read 5 ROUND SECOND  # 20 more that are graded right. Counted apart
    python reading.py read 6 ROUND SECOND  # and the disputed ones of those
    python reading.py answers           # writes the list of the authors' own answers
    python reading.py read 7 ROUND SECOND  # 20 of those, by a fresh reader. Counted apart as well
    python reading.py read 8 ROUND SECOND  # and the disputed ones of those
    python reading.py read 9 ROUND SECOND  # the 20 of reader 5 once more, as that one failed
    python reading.py read 10 ROUND SECOND # and what 5 or 9 disputes. Both come before reader 7
    python reading.py result            # how the controls went, and how many grades are wrong
    python reading.py table             # all three checks side by side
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
# And the one of the same day: only the authors' own answers, which no reader had seen so far.
OWN, MOST_OF_OWN = 20, 2
READERS = range(1, 11)  # Each odd one reads what is drawn, and the next one what is disputed.
# Reader 5 rejected two controls that we had called correct, and both were wrong. It stays failed.
# The owner decided on 27 December 2026 that one new reader, 9, reads the same 20 pieces.
FAILED, INSTEAD = 5, 9
COUNTED = (1, 3, INSTEAD, 7)
REMOVED = HERE / "controls-removed.json"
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


def answers(batches: Iterable[str] = BATCHES) -> dict[str, Row]:
    """The authors' own answers as the exam uses them, by fingerprint. Not of settled tasks."""
    found = {}
    for batch in batches:
        rows = [json.loads(p.read_text()) for p in sorted((agents.place(batch) / "work").glob("*"))]
        for task in agents.names(batch):
            if settled(batch, task):
                continue
            # The same work counts once in the exam, and then as the agent's.
            seen = {agents.same(row["files"]) for row in rows
                    if row["task"] == task and row["label"] in ("right", "wrong")}  # fmt: skip
            for who, files in agents.right_answers(batch, task).items():
                if agents.same(files) not in seen:
                    seen.add(agents.same(files))
                    found[gradecheck.fingerprint(f"{batch}/{task}", files)] = {
                        "batch": batch, "task": task, "name": f"{batch}/{task}", "files": files,
                        "correct": True, "by": who,
                    }  # fmt: skip
    return found


def write_answers() -> None:
    path = KEPT / "answers.txt"
    if path.exists():
        raise SystemExit("there is a list already, and it does not change")
    rows = [(piece, row["name"], f"right:{row['by']}") for piece, row in answers().items()]
    text = gradecheck.sheet(secrets.token_hex(16), rows)
    path.touch(mode=0o600)
    path.write_text(text)
    print(json.dumps({
        "answers": len(rows), "by": dict(Counter(row[2] for row in rows)),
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


def removed() -> dict[str, str]:
    """The practice pieces that are no control any more, each with the reason."""
    found: dict[str, str] = json.loads(REMOVED.read_text())["were controls"]
    return found


def usable() -> dict[str, Row]:
    return {name: row for name, row in practice().items() if name not in removed()}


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
        case 7 if second:
            done = [*twenty, *pieces_for(3, first, second), *pieces_for(5, first, second)]
            tasks = {row.split()[0]: row.split()[1] for row in text.splitlines()[1:]}
            own = (KEPT / "answers.txt").read_text()
            return gradecheck.draw(own, f"{second}:answers", OWN, {tasks[one] for one in done})
        case 9:
            return pieces_for(FAILED, first, second)
        case 2 | 4 | 8 | 10:
            return disputed(reader - 1)
    raise SystemExit(__doc__)


def disputed(reader: int) -> list[str]:
    """What reader 5 disputed goes to the second reader too, so that nothing gets lost."""
    readers = (FAILED, INSTEAD) if reader == INSTEAD else (reader,)
    rows = [item for n in readers for item in said(n)["pieces"].items()]
    return list(dict.fromkeys(piece for piece, row in rows if not row["agrees"]))


def failed(readers: Iterable[int]) -> bool:
    """Whether the controls stop everything. The owner has decided about reader 5, and no other."""
    return not all(said(n)["passed"] for n in readers if n != FAILED or not said_already(INSTEAD))


def said_already(reader: int) -> bool:
    return (folder_of(reader) / "said.json").exists()


def before_this(reader: int) -> int:
    """The reader whose turn was directly before."""
    if reader == INSTEAD:
        return FAILED
    if reader == 7:
        return INSTEAD + 1 if folder_of(INSTEAD + 1).exists() else INSTEAD
    return reader - 1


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
    earlier = [n for n in READERS if folder_of(n).exists()]
    if failed(n for n in earlier if (reader, n) != (INSTEAD, FAILED)):
        raise SystemExit("a reader failed the controls, so the owner decides")
    if reader == INSTEAD and FAILED not in earlier:
        raise SystemExit("it reads once more what reader 5 read, and that one has not read")
    if reader == 7 and (
        INSTEAD not in earlier or (disputed(INSTEAD) and INSTEAD + 1 not in earlier)
    ):
        raise SystemExit("the check before this one is not complete")
    first = gradecheck.value(first_round)
    second = gradecheck.value(second_round) if second_round else None
    all_of_them = answers() if reader in (7, 8) else graded()
    ours = {}
    for piece in pieces_for(reader, first, second):
        row = all_of_them[piece]
        ours[piece] = row | {
            "step": agents.brief_of(row["batch"], row["task"]),
            "before": agents.before(row["batch"], row["task"]),
        }
    if not ours:
        raise SystemExit("nothing is disputed, so there is nothing to read")
    if reader > 4:  # The first value is known already, so nothing here may follow it.
        if not second:
            raise SystemExit(__doc__)
        first = second
    used = [name for n in earlier for name in said(n)["controls"]]
    try:
        given = controls(usable(), first, reader, used)
    except ValueError:
        if reader < 7:
            raise
        # None are left that nobody had. This reader is as fresh, so only the last one's are out.
        given = controls(usable(), first, reader, said(before_this(reader))["controls"])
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
    read = [one for n in (1, 3, INSTEAD) if folder_of(n).exists() for one in said(n)["pieces"]]
    wrong = wrong_grades((1, 3, INSTEAD))[1]

    def many(some: list[str], grade: str) -> int:
        return sum(grades[one] == grade for one in some)

    return {grade: (many(read, grade), many(wrong, grade)) for grade in ("right", "wrong")}


# A task with a wrong grade

# Added to the brief for the reader who settles, who otherwise gets what the tests disagree on.
BOTH_MAY_BE_WRONG = """

**In this folder, `doubted-1` and so on are all the answers to the task that others gave,** whether
the two sets of tests accept them or not. Both sets can agree and still be wrong, in either
direction. So the text decides about each of these answers, and not how the tests ended. The same
holds for `right-a` and `right-b`. If the text rules one of them out, name it in `at_fault`.
"""


def settle() -> None:
    """A fresh session settles the next task with a wrong grade, from its text and for all pieces.

    It is told that both sets of tests may be wrong, and not which piece the readers rejected, nor
    why. Then code checks what it handed in, and grades the pieces with its tests. The published
    list stays as it is.
    """
    if failed(n for n in READERS if folder_of(n).exists()):
        raise SystemExit("a reader failed the controls, so the owner decides")
    rows, (_, wrong) = graded(), wrong_grades(COUNTED)
    known = rows | (answers() if folder_of(7).exists() else {})
    left = sorted({(known[one]["batch"], known[one]["task"]) for one in wrong if one in known})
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
    if passed_over := asyncio.run(rejected_but_not_named(away / task)):
        raise SystemExit(f"STOP: the final tests refuse {passed_over}, and the session names none")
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


async def rejected_but_not_named(folder: Path) -> list[str]:
    """Authors' answers that fail what the session settled on, but that it did not find at fault.
    The exam would still take such an answer as right."""
    if not (folder / "final.py").exists():
        return []
    base = [folder / "before"] if (folder / "before").exists() else []
    named = json.loads((folder / "settled.json").read_text())["at_fault"]
    return [
        name for name in ("right-a", "right-b")
        if name not in named
        and await authors.tried(authors.code_in(*base, folder / name), folder / "final.py")
    ]  # fmt: skip


def labels(batch: str, task: str) -> dict[str, str]:
    rows = {p.name: json.loads(p.read_text()) for p in (agents.place(batch) / "work").glob("*")}
    return {name: row["label"] for name, row in rows.items() if row["task"] == task}


def result() -> None:
    readers = [n for n in READERS if folder_of(n).exists()]
    for reader in readers:
        show(reader)
    if failed(readers):
        raise SystemExit("STOP: a reader failed the controls. The owner decides")
    for reader in COUNTED:
        if reader in readers and disputed(reader) and reader + 1 not in readers:
            raise SystemExit(f"next: reader {reader + 1} reads the disputed ones")
    for reader, what, most in (
        (INSTEAD, "right grades", MOST_OF_EXTRA), (7, "authors' answers", MOST_OF_OWN),
    ):  # fmt: skip
        many, wrong = wrong_grades((reader,))
        if many:
            print(json.dumps({f"apart, {what} that were read": many, "wrong": len(wrong)}))
        if len(wrong) > most:
            raise SystemExit(f"STOP: too many of the {what} are wrong. The owner decides")
    for grade, (read, bad) in by_grade().items():
        print(json.dumps({f"graded {grade}, read in all": read, "wrong grades": bad}))
    many, wrong = wrong_grades()
    print(json.dumps({"read": many, "wrong grades": len(wrong)}))
    if many == FIRST and wrong:
        raise SystemExit("next: 40 more, by the second round")
    if len(wrong) > MOST_WRONG:
        raise SystemExit("STOP: too many grades are wrong. The owner decides")
    print("the grades can be used" + (", once these tasks are settled" if wrong else ""))


def table() -> None:
    """The three checks side by side, for the owner. Refuses while one of them is not complete."""
    readers = [n for n in READERS if folder_of(n).exists()]
    if not set(COUNTED) <= set(readers):
        raise SystemExit("the three checks are not complete")
    for reader in COUNTED:
        if disputed(reader) and reader + 1 not in readers:
            raise SystemExit(f"next: reader {reader + 1} reads the disputed ones")
    if failed(readers):
        raise SystemExit("STOP: a reader failed the controls. The owner decides")
    lines = [
        line.split() for name in ("list.txt", "answers.txt")
        for line in (KEPT / name).read_text().splitlines()[1:]
    ]  # fmt: skip
    grades = {piece: grade for piece, _, grade in lines}
    print("| Check | Read | Graded right / wrong | Disputed | Wrong grades "
          "| Said right, is wrong | Said wrong, is right | Stops if more than |")  # fmt: skip
    print("|---|---|---|---|---|---|---|---|")
    for title, some, most in (
        ("The agents' work, any grade", (1, 3), MOST_WRONG),
        ("The agents' work, graded right", (INSTEAD,), MOST_OF_EXTRA),
        ("The authors' own answers", (7,), MOST_OF_OWN),
    ):
        read_ = [one for n in some for one in said(n)["pieces"]]
        wrong = wrong_grades(some)[1]
        right = [sum(grades[one].startswith("right") for one in these) for these in (read_, wrong)]
        cells = [
            len(read_), f"{right[0]} / {len(read_) - right[0]}",
            sum(len(disputed(n)) for n in some), len(wrong), right[1], len(wrong) - right[1], most,
        ]  # fmt: skip
        print(f"| {title} | {' | '.join(map(str, cells))} |")
    by = Counter(grades[one].removeprefix("right:") for one in said(7)["pieces"])
    print(f"\nOf the authors' answers, {by['right-a']} are by the first author and "
          f"{by['right-b']} by the second.")  # fmt: skip
    caught = [said(n)["wrong grades caught"] for n in readers]
    refused = [said(n)["right grades rejected"] for n in readers]
    print(f"Controls of the {len(readers)} readers: {caught} of 5 wrong grades caught, "
          f"and {refused} of 5 right ones rejected.")  # fmt: skip
    if FAILED in readers:
        print(f"Reader {FAILED} failed them, so its own reading does not count. What it disputed "
              f"went to reader {INSTEAD + 1} all the same.")  # fmt: skip


if __name__ == "__main__":
    os.nice(15)
    match sys.argv[1:]:
        case ["list"]:
            write_list()
        case ["read", reader, first]:
            read(int(reader), int(first))
        case ["answers"]:
            write_answers()
        case ["table"]:
            table()
        case ["read", "3" | "7" | "8" | "9" | "10" as reader, first, second]:
            read(int(reader), int(first), int(second))
        case ["result"]:
            result()
        case ["settle"]:
            settle()
        case _:
            raise SystemExit(__doc__)
