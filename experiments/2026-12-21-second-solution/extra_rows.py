"""The rows that the owner asked for before the score was in. They change no rule and no verdict.

    python extra_rows.py

What the method adds is judged on the wrong pieces that no approved example catches.
"""

from collections import Counter
from typing import Any

import run_second as r

Row = dict[str, Any]


def pieces() -> list[Row]:
    r.use_new_tasks()
    checks = r.load("checks-examples")
    owner = {row["task"]: row for row in r.load("example-outcomes")}
    items = {item["id"]: item for item in r.load("work")}
    found = []
    for row in r.load("opinions"):
        sets = [one for one in checks if one["task"] == row["task"]]
        for name, item in row["work"].items():
            known = items.get(name, {"correct": True, "source": "written"})
            before = vars(r)["first"].judge(sets, owner[row["task"]], name, False, True, False)
            after = r.held_back(before, item, "two agree")
            results = owner[row["task"]]["after"][name]
            found.append(
                item
                | {"name": name, "task": row["task"], "before": before, "after": after}
                | {"correct": known["correct"], "source": known["source"]}
                | {"example": any(one[0] != "passed" for one in results)}
            )
    return found


def reason(piece: Row) -> str:
    return min(piece["groups"], default="not flagged")


def main() -> None:
    every = pieces()
    wrong = [piece for piece in every if not piece["correct"]]
    print("Wrong pieces | all | caught by an example | not caught by one. Of those, by the checks:")
    print("caught | unproven | missed. And missed with second solutions:")
    for label, source in (("Planted by us", "written"), ("Qwen's own", "worker")):
        part = [piece for piece in wrong if piece["source"] == source]
        left = [piece for piece in part if not piece["example"]]
        before = Counter(piece["before"] for piece in left)
        after = Counter(piece["after"] for piece in left)
        cells = (len(part), len(part) - len(left), len(left), before["not_done"])
        print(label, *cells, before["unproven"], before["done"], after["done"], sep=" | ")
        print("  flagged:", dict(Counter(map(reason, left))))
    print("\nThe wrong pieces that no example catches:")
    for piece in wrong:
        if not piece["example"]:
            shown = f"{piece['shows']} of {piece['total']} cases show it"
            print(
                f"- {piece['name']}: {piece['before']} -> {piece['after']},",
                f"{reason(piece)}, {shown}",
            )
    print("\nCorrect pieces that differ from the second solutions:")
    for piece in every:
        if piece["correct"] and piece["differ"]:
            print(f"- {piece['name']}: {piece['before']} -> {piece['after']}, {piece['groups']}")
            for case in piece["shortest"][:2]:
                print(f"    {case['calls']}: {case['work'][:90]} | others: {case['others'][:90]}")


if __name__ == "__main__":
    main()
