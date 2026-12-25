"""The counts of the tries on batches 2 to 15, before anything is graded.

Counts only: it prints no task, no name of one and no work, and it grades nothing.

python experiments/2026-12-22-sealed-set/counts.py          shows the counts, changes nothing
python experiments/2026-12-22-sealed-set/counts.py settle   once, after the last try: the first of
                                                            two tries counts, as the owner decided
"""

from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

Row = dict[str, Any]

HERE = Path(__file__).parent
TRIES = Path.home() / ".local/share/agent-facilitator/sealed-authors"
BATCHES = range(2, 16)
PLANNED = 14 * 10 * 3  # For each agent: batches, tasks, tries.
WHO = ("qwen", "gemma")

# The try of docs/incidents/CUT-OFF-LOST: stopped by its limit in the middle of a reply.
LOST = "/v1/messages 502 no answer: ClientConnectionResetError"


def read(path: Path) -> Row:
    row: Row = json.loads(path.read_text())
    return row


def lost_try(folder: Path) -> list[Path]:
    """Thrown out as a fault of the server, although only the time limit had stopped it."""
    return [
        path
        for path in sorted(folder.glob("b*/thrown-out/*.json"))
        if (row := read(path))["why"] == "server" and row["cut off"] and row["errors"] == [LOST]
    ]


def settle(folder: Path) -> None:
    """The first try counts. The second is kept beside it, and nothing is deleted."""
    if any(folder.glob("b*/running.json")) or len(list(kept(folder))) != PLANNED * len(WHO):
        raise SystemExit("not yet: the tries have not ended")
    if any("label" in read(path) for path in kept(folder)):
        raise SystemExit("too late: something is graded")
    paths = lost_try(folder)
    if len(paths) != 1:
        raise SystemExit(f"this is meant for one try, and there are {len(paths)}")
    first = read(paths[0])
    batch, name = paths[0].parent.parent, first["name"]
    second, aside = batch / "work" / f"{name}.json", batch / "not-counted" / f"{name}.json"
    aside.parent.mkdir(exist_ok=True)
    if aside.exists():
        raise SystemExit("this was done before")
    second.rename(aside)  # First, so that neither is ever lost.
    second.write_text(
        json.dumps({k: v for k, v in first.items() if k not in ("name", "why")}, indent=1)
    )
    paths[0].rename(batch / "not-counted" / "the-first-as-it-was-thrown-out.json")


def kept(folder: Path) -> list[Path]:
    return [path for n in BATCHES for path in sorted((folder / f"b{n}" / "work").glob("*.json"))]


def reason(row: Row) -> str:
    if row["why"] != "server":
        return {"interrupted": "stopped for the owner's own work", "busy": "a busy computer"}[
            row["why"]
        ]
    if row["errors"] == [LOST]:
        return "BY MISTAKE: the time limit, taken for a fault of the server"
    return "the model server was stuck: 3 errors in a row, and all fine after loading it again"


def told(folder: Path) -> list[str]:
    rows = [read(path) for path in kept(folder)]
    out = [f"{'':34}" + "".join(f"{who:>8}" for who in (*WHO, "both"))]

    def line(name: str, count: Counter[str]) -> None:
        numbers = [count[who] for who in WHO]
        out.append(f"{name:34}" + "".join(f"{n:8}" for n in (*numbers, sum(numbers))))

    ended = {
        "ended by themselves": [r for r in rows if not r["cut off"] and r["ended"] == "finished"],
        "cut off by the time limit": [r for r in rows if r["cut off"]],
        "broke off with an error": [
            r for r in rows if not r["cut off"] and r["ended"] != "finished"
        ],
    }
    line("planned", Counter(dict.fromkeys(WHO, PLANNED)))
    line("done, and counted", Counter(row["agent"] for row in rows))
    for name, some in ended.items():
        line(f"  {name}", Counter(row["agent"] for row in some))
    done = Counter(row["agent"] for row in rows)
    line("left", Counter({who: PLANNED - done[who] for who in WHO}))
    away = [read(path) for path in sorted(folder.glob("b*/thrown-out/*.json"))]
    line("thrown out, and done again", Counter(row["name"].split("-")[0] for row in away))
    aside = [
        path
        for path in folder.glob("b*/not-counted/*.json")
        if path.name != "the-first-as-it-was-thrown-out.json"
    ]
    line("second tries, not counted", Counter(path.name.split("-")[0] for path in aside))
    out += ["", "Why a try was thrown out:"]
    for (who, why), many in sorted(
        Counter((r["name"].split("-")[0], reason(r)) for r in away).items()
    ):
        out.append(f"  {many} x {who}: {why}")
    out.append(f"\nGraded so far: {sum('label' in row for row in rows)}")
    return out


def changed(code: Path) -> list[str]:
    """The files of the frozen verifier that are not what they were when it was frozen."""
    frozen = read(HERE / "setup.json")["verifier"]["code"]
    return [
        name
        for name, print_ in frozen.items()
        if not (code / name).exists()
        or hashlib.sha256((code / name).read_bytes()).hexdigest() != print_
    ]


def main() -> None:
    if sys.argv[1:] == ["settle"]:
        settle(TRIES)
    print("\n".join(told(TRIES)))
    code = HERE.parent.parent
    print("Files of the frozen verifier that have changed:", ", ".join(changed(code)) or "none")


if __name__ == "__main__":
    main()
