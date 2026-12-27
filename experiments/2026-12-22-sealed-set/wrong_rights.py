"""What wrong grades that say "right" could do to the score. See the README.

    python wrong_rights.py    # refuses until the score is on GitHub

Written before any sealed task ran, by the owner's decision. A piece that is graded right and has a
mistake anyway changes two numbers: if the verifier rejects it, that counts as a false alarm and was
none. If it calls it done, that counts as fine and was a missed mistake. Nobody knows which pieces
those are, so this shows both ends. It changes nothing in the score.
"""

from __future__ import annotations

import json
import math
from collections import Counter
from typing import Any

import lost_checks
import reading
import sealed_verifier as v

from facilitator.core.bars import surely_below

Row = dict[str, Any]
KINDS = ("by the agents", "by the authors")


def _up_to(hits: int, cases: int, rate: float) -> float:
    return sum(math.comb(cases, k) * rate**k * (1 - rate) ** (cases - k) for k in range(hits + 1))


def between(hits: int, cases: int) -> tuple[float, float]:
    """The 95% range of the true rate, by Clopper and Pearson."""

    def where(hits: int, chance: float) -> float:
        low, high = 0.0, 1.0
        for _ in range(60):
            middle = (low + high) / 2
            low, high = (middle, high) if _up_to(hits, cases, middle) > chance else (low, middle)
        return low

    least = where(hits - 1, 0.975) if hits else 0.0
    return least, where(hits, 0.025) if hits < cases else 1.0


def counted(tasks: list[Row], key: Row, results: list[Row]) -> dict[str, Counter[str]]:
    """How the pieces of the small tasks ended, by the rule that counts."""
    found = {kind: Counter[str]() for kind in (*KINDS, "wrong")}
    for task, result in zip(tasks, results, strict=True):
        if result["task"] != task["name"]:
            raise SystemExit("the results do not fit the tasks")
        for name, work in result["work"].items():
            if key[name]["large"]:
                continue
            kind = KINDS[key[name]["source"] == "written"] if key[name]["correct"] else "wrong"
            found[kind][work["states"][v.RULES[0]]] += 1
    return found


def ends(found: dict[str, Counter[str]], failed: dict[str, int]) -> Row:
    """The fewest and the most false alarms and missed mistakes, if so many of each kind failed."""
    right = sum((found[kind] for kind in KINDS), Counter[str]())
    wrong, out = found["wrong"], sum(failed.values())
    none = sum(min(failed[kind], found[kind]["not_done"]) for kind in KINDS)
    # At the other end, as many of them as can be were called done.
    passed = sum(min(failed[kind], found[kind]["done"]) for kind in KINDS)
    # More than the unproven and the done ones can't have failed without being rejected.
    forced = sum(max(0, failed[kind] - found[kind].total() + found[kind]["not_done"])
                 for kind in KINDS)  # fmt: skip
    return {
        "right": right.total() - out, "wrong": wrong.total() + out,
        "alarms": (right["not_done"] - none, right["not_done"] - forced),
        "missed": (wrong["done"], wrong["done"] + passed),
    }  # fmt: skip


def told(found: dict[str, Counter[str]], read: tuple[int, int]) -> list[str]:
    """`read` is how many right grades the readers looked at, and how many of them were wrong."""
    many, failed = read
    low, high = between(failed, many)
    lines = [
        f"Of {many} grades that say right, the readers found {failed} wrong. That can mean "
        f"{low:.1%} to {high:.1%} of all of them, at 95% confidence.\n",
        "| Right pieces | Number | Rejected | Unproven | Called done |", "|---|---|---|---|---|",
        *(f"| {kind} | {found[kind].total()} | {found[kind]['not_done']} "
          f"| {found[kind]['unproven']} | {found[kind]['done']} |" for kind in KINDS),
        "\n| If this many of them have a mistake after all | False alarms "
        "| At most 1 in 10? | Missed mistakes | Surely under 1 in 20? |", "|---|---|---|---|---|",
    ]  # fmt: skip

    def row(title: str, failed: dict[str, int]) -> str:
        end = ends(found, failed)
        (few, most), (least, missed) = end["alarms"], end["missed"]
        held = [["NO", "yes"][n * 10 <= end["right"]] for n in (few, most)]
        sure = [["NO", "yes"][surely_below(n, end["wrong"], 1 / 20)] for n in (least, missed)]
        said = [
            f"{few} to {most} of {end['right']}",
            ", or ".join(dict.fromkeys(held)),
            f"{least} to {missed} of {end['wrong']}",
            ", or ".join(dict.fromkeys(sure)),
        ]
        if not sum(failed.values()):
            said[0], said[2] = f"{few} of {end['right']}", f"{least} of {end['wrong']}"
        return f"| {title} | {' | '.join(said)} |"

    lines.append(row("none, as in the score", dict.fromkeys(KINDS, 0)))
    shares = [("as many as the readers found", failed / many), ("the top of that range", high)]
    for who, kinds in (("only of the agents' pieces", KINDS[:1]), ("of the authors' too", KINDS)):
        for title, share in shares:
            out = {kind: math.ceil(share * found[kind].total() - 1e-9) if kind in kinds else 0
                   for kind in KINDS}  # fmt: skip
            lines.append(row(f"{title}, {who}: {sum(out.values())}", out))
    return lines


def main() -> None:
    lost_checks.must_be_published()
    tasks, key = (
        json.loads((lost_checks.SET / f"{name}.json").read_text()) for name in ("tasks", "key")
    )
    folder = lost_checks.SET / "results"
    results = [json.loads((folder / f"{n:03}.json").read_text()) for n in range(1, len(tasks) + 1)]
    print("\n".join(told(counted(tasks, key, results), reading.by_grade()["right"])))


if __name__ == "__main__":
    main()
