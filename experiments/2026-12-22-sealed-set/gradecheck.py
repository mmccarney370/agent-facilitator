"""Draws the pieces for the check of the grades, so that nobody can steer the draw.

    python gradecheck.py rounds HOURS       # the two rounds to name, the first in so many hours
    python gradecheck.py value ROUND        # what that round gave
    python gradecheck.py draw LIST ROUND N [FIRST]  # which N pieces, not from the tasks of FIRST

LIST holds one line for each graded piece: its fingerprint, its task and its grade. Its first line
is a random word, so that its published SHA-256 says nothing before the list itself is published.

The value comes from drand's network "quicknet", which gives one every three seconds. Anybody can
look it up later. We ask four servers, and at least two have to answer and agree. We do not check
the signature itself, but it is written down, so anybody can. If too few answer we wait, and never
take another round.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import math
import sys
import time
import urllib.request
from collections.abc import Collection
from pathlib import Path
from typing import Any

CHAIN = "52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971"
SERVERS = (
    "https://api.drand.sh", "https://api2.drand.sh", "https://api3.drand.sh",
    "https://drand.cloudflare.com",
)  # fmt: skip
BEGAN, EVERY = 1692803367, 3
LATER = 24 * 3600  # So long after the first round comes the one for the 40 more.


def round_at(when: float) -> int:
    """The first round that comes out at this time or later."""
    return math.ceil((when - BEGAN) / EVERY) + 1


def comes_out(number: int) -> int:
    return BEGAN + (number - 1) * EVERY


def agreed(number: int, rows: Collection[dict[str, Any]]) -> str:
    said = {row["signature"] for row in rows if row["round"] == number}
    if len(rows) < 2 or len(said) != 1 or any(row["round"] != number for row in rows):
        raise SystemExit("fewer than two servers answered, or they do not agree. Try again later")
    found = hashlib.sha256(bytes.fromhex(said.pop())).hexdigest()
    if any(row.get("randomness", found) != found for row in rows):
        raise SystemExit("the value does not belong to the signature")
    return found


def value(number: int) -> str:
    rows = []
    for server in SERVERS:
        url = f"{server}/{CHAIN}/public/{number}"
        asked = urllib.request.Request(url, headers={"User-Agent": "curl/8"})
        with contextlib.suppress(OSError, ValueError):
            with urllib.request.urlopen(asked, timeout=8) as reply:
                rows.append(json.load(reply))
    return agreed(number, rows)


def fingerprint(task: str, files: dict[str, str]) -> str:
    return hashlib.sha256(json.dumps([task, files], sort_keys=True).encode()).hexdigest()


def sheet(word: str, pieces: Collection[tuple[str, str, str]]) -> str:
    """The list. `pieces` are fingerprint, task and grade, and the order never depends on us."""
    if len({one[0] for one in pieces}) != len(pieces):
        raise ValueError("a piece is there twice")
    return "\n".join([word, *(" ".join(one) for one in sorted(pieces))]) + "\n"


def draw(text: str, given: str, number: int, without: Collection[str] = ()) -> list[str]:
    """The pieces in the order of SHA-256("value:fingerprint"), at most one from a task."""
    rows = [line.split() for line in text.splitlines()[1:]]
    rows.sort(key=lambda row: hashlib.sha256(f"{given}:{row[0]}".encode()).hexdigest())
    found: dict[str, str] = {}
    for piece, task, _ in rows:
        if task not in without:
            found.setdefault(task, piece)
    if len(found) < number:
        raise ValueError("there are too few tasks")
    return list(found.values())[:number]


def main() -> None:
    match sys.argv[1:]:
        case ["rounds", hours]:
            first = round_at(time.time() + float(hours) * 3600)
            for number in (first, first + LATER // EVERY):
                print(
                    number, time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(comes_out(number)))
                )
        case ["value", number]:
            print(value(int(number)))
        case ["draw", path, number, many, *before]:
            text = Path(path).read_text()
            tasks = {line.split()[0]: line.split()[1] for line in text.splitlines()[1:]}
            done = {tasks[one] for name in before for one in Path(name).read_text().split()}
            print("\n".join(draw(text, value(int(number)), int(many), done)))
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
