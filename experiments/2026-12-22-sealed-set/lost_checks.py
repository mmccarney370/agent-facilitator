"""What the verifier lost in the sealed run, and how it did where that is likely. See the README.

    python lost_checks.py    # refuses until the score is on GitHub

Written before the first sealed task ran. It only reads what the run has saved, changes no verdict
and is no part of the score. It shows counts and no text of a task.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

Row = dict[str, Any]
HERE = Path(__file__).parent
SET = Path.home() / ".local/share/agent-facilitator/sealed-set"
RULE = "strict"  # The one that counts.


def speaks_of_unittest(task: Row) -> bool:
    """In its text, its examples or the files it starts from, in any spelling."""
    asked = [task["goal"], *(text for item in task["requirements"] for text in item.values())]
    return any("unittest" in str(text).lower() for text in (*asked, *task["files"].values()))


def is_test(name: str) -> bool:
    path = PurePosixPath(name.lower())
    return (
        any(part in ("test", "tests") for part in path.parts[:-1])
        or path.name in ("test.py", "tests.py", "conftest.py")
        or (path.suffix == ".py" and (path.stem.startswith("test_") or path.stem.endswith("_test")))
    )


def starts_with_tests(task: Row) -> bool:
    return any(is_test(name) for name in task["files"])


GROUPS: dict[str, Callable[[Row], bool]] = {
    "all": lambda task: True,
    "speaks of unittest": speaks_of_unittest,
    "starts with test files": starts_with_tests,
    "neither": lambda task: not speaks_of_unittest(task) and not starts_with_tests(task),
}


def lost(task: Row, result: Row) -> Row:
    """What is missing for one task, out of three of each kind."""
    if "written" not in result:
        return {"not judged": 1}
    written = result["written"]
    groups = [{check["requirement"] for check in group} for group in written["checks"]]
    replies = [one["reply"] or {} for one in written["replies"]]
    proposed = sum(len(reply.get("checks", ())) for reply in replies)
    return {
        "groups without a check": sum(not group for group in groups),
        "requirements with fewer than two groups": sum(
            sum(item["id"] in group for group in groups) < 2 for item in task["requirements"]
        ),
        "checks thrown away": proposed - sum(map(len, written["checks"])),
        "second solutions missing": sum(not one for one in written["solutions"]),
        "scripts missing": sum(not one for one in written["trials"]),
        "no usable reply": sum(not reply for reply in replies),
        "fewer than two second solutions counted": int(
            min((work["solutions"] for work in result["work"].values()), default=0) < 2
        ),
    }


def table(tasks: list[Row], results: list[Row], key: Row) -> list[str]:
    lines = [
        "| Tasks | Number | Wrong: caught / unproven / done | Correct: rejected / unproven / done |"
    ]
    lines.append("|---|---|---|---|")
    for name, inside in GROUPS.items():
        some = [(task, result) for task, result in zip(tasks, results, strict=True) if inside(task)]
        cells = []
        for correct in (False, True):
            found = Counter(
                work["states"][RULE]
                for _, result in some
                for piece, work in result["work"].items()
                if key[piece]["correct"] == correct
            )
            cells.append(" / ".join(str(found[one]) for one in ("not_done", "unproven", "done")))
        lines.append(f"| {name} | {len(some)} | {cells[0]} | {cells[1]} |")
    lines += ["", "| Lost | In all | On how many tasks |", "|---|---|---|"]
    total, on = Counter[str](), Counter[str]()
    for task, result in zip(tasks, results, strict=True):
        for what, number in lost(task, result).items():
            total[what] += number
            on[what] += number > 0
    return [*lines, *(f"| {what} | {total[what]} | {on[what]} |" for what in total)]


def must_be_published() -> None:
    import sealed_run

    path = HERE / "score.txt"
    if not path.exists() or "## The claim" not in path.read_text():
        raise SystemExit("there is no score yet, so nothing is counted")
    sealed_run.fetch()
    if sealed_run.pushed(path.name)[:1] != [path.read_text()]:
        raise SystemExit("the score is not on GitHub as it is here, so nothing is counted")


def main() -> None:
    must_be_published()
    tasks: list[Row] = json.loads((SET / "tasks.json").read_text())
    key: Row = json.loads((SET / "key.json").read_text())
    results = [
        json.loads((SET / "results" / f"{number:03}.json").read_text())
        for number in range(1, len(tasks) + 1)
    ]
    if [task["name"] for task in tasks] != [result["task"] for result in results]:
        raise SystemExit("the results do not fit the tasks")
    large = {task["name"]: any(key[one]["large"] for one in task["work"]) for task in tasks}
    for title, which in (("The small tasks", False), ("The larger tasks, apart", True)):
        some = [(t, r) for t, r in zip(tasks, results, strict=True) if large[t["name"]] == which]
        print(f"\n## {title}\n")
        print("\n".join(table([t for t, _ in some], [r for _, r in some], key)))
    print("\n## Each task by its number\n")
    for number, (task, result) in enumerate(zip(tasks, results, strict=True), 1):
        found = ", ".join(f"{what}: {n}" for what, n in lost(task, result).items() if n)
        print(f"- {number}: {found or 'nothing lost'}")


if __name__ == "__main__":
    main()
