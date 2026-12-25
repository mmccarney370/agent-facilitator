"""Were more tries of the sealed set cut off while large files were being downloaded?

Counts only: it prints no task and no name, and it grades nothing. The times of the downloads come
from the system's log, and the traffic from its statistics (sar). No other drive is read.

python experiments/2026-12-25-downloads/cutoffs.py
"""

from __future__ import annotations

import json
import random
import re
import subprocess
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

TRIES = Path.home() / ".local/share/agent-facilitator/sealed-authors"
BEGAN = datetime(2026, 12, 24, 15, 11, 18).timestamp()
ENDED = datetime(2026, 12, 25, 7, 1, 27).timestamp()
LIMIT = 5  # Minutes.
# The tries that were running then: 14 batches of 10 tasks, 2 agents, 3 tries. Batch 1 is in the
# sealed set too, but its 140 tries were over and graded on 23 December.
BATCHES, PLANNED = range(2, 16), 14 * 10 * 2 * 3


@dataclass(frozen=True)
class Try:
    who: str
    task: str
    batch: int
    number: int
    cut: bool
    began: float
    ended: float

    @property
    def when(self) -> str:
        """One that ran for any part of the downloads is counted as during them."""
        if self.ended < BEGAN:
            return "before"
        return "after" if self.began > ENDED else "during"


def tries() -> list[Try]:
    found = []
    for path in TRIES.glob("b*/work/*.json"):
        batch = int(path.parts[-3][1:])
        if batch not in BATCHES:
            continue
        row = json.loads(path.read_text())
        if row["minutes"] == LIMIT:
            end = path.stat().st_mtime
            cut, task = bool(row["cut off"]), f"{batch}/{row['task']}"
            number = int(path.stem.rpartition("-")[2])
            found.append(Try(row["agent"], task, batch, number, cut, end - row["seconds"], end))
    return found


def traffic() -> dict[float, float]:
    """MB a second that came in, for each stretch of ten minutes, by the time of its end."""
    load: dict[float, float] = defaultdict(float)
    for day in (24, 25):
        said = subprocess.run(
            ["sar", "-n", "DEV", "-f", f"/var/log/sysstat/sa{day}"],
            capture_output=True, text=True, check=False,
            env={"LC_ALL": "C", "S_TIME_FORMAT": "ISO", "PATH": "/usr/bin:/bin"},
        ).stdout  # fmt: skip
        for line in said.splitlines():
            word = line.split()
            if len(word) < 7 or not re.fullmatch(r"\d\d:\d\d:\d\d", word[0]):
                continue
            if word[1] != "IFACE" and not re.match(r"lo|docker|veth|br-", word[1]):
                time = datetime.strptime(f"2026-12-{day} {word[0]}", "%Y-%m-%d %H:%M:%S")
                load[time.timestamp()] += float(word[4]) / 1024
    return load


def share(some: list[Try]) -> str:
    cut = sum(one.cut for one in some)
    return f"{cut:4} of {len(some):4} = {100 * cut / len(some):5.1f}%" if some else "   none"


def margin(first: list[Try], second: list[Try], rounds: int = 4000) -> str:
    """How much larger the second share is, drawing whole tasks: their tries are alike."""
    draw = random.Random(1)

    def drawn(some: list[Try]) -> list[float]:
        by: dict[str, list[bool]] = defaultdict(list)
        for one in some:
            by[one.task].append(one.cut)
        tasks = [(sum(cut), len(cut)) for cut in by.values()]
        found = []
        for _ in range(rounds):
            picked = draw.choices(tasks, k=len(tasks))
            found.append(sum(cut for cut, _ in picked) / sum(many for _, many in picked))
        return found

    apart = sorted(b - a for a, b in zip(drawn(first), drawn(second), strict=True))
    low, high = apart[int(rounds * 0.025)], apart[int(rounds * 0.975)]
    middle = sum(o.cut for o in second) / len(second) - sum(o.cut for o in first) / len(first)
    return (
        f"{100 * middle:+.1f} points, and with 95% confidence {100 * low:+.0f} to {100 * high:+.0f}"
    )


def main() -> None:
    every = tries()
    different = {(one.batch, one.task, one.who, one.number) for one in every}
    print(f"{len(different)} of {PLANNED} planned tries are done, {PLANNED - len(different)} left.")
    aside = sum(len(list(TRIES.glob(f"b{n}/thrown-out/*.json"))) for n in BATCHES)
    print(f"Counted twice: {len(every) - len(different)}. Thrown out, not counted: {aside}\n")
    for who in ("both", *sorted({one.who for one in every})):
        some = [one for one in every if who in ("both", one.who)]
        for when in ("before", "during", "after"):
            print(f"{who:6} {when:7} {share([one for one in some if one.when == when])}")
        first, second = ([one for one in some if one.when == when] for when in ("before", "during"))
        print(f"{who:6} during against before: {margin(first, second)}\n")
    load = traffic()

    def came_in(one: Try) -> float:
        rates = [mb for end, mb in load.items() if one.began < end < one.ended + 600]
        return sum(rates) / len(rates) if rates else 0

    during = [(came_in(one), one) for one in every if one.when == "during"]
    print("During the downloads, by what came in a second:")
    for low, high in ((0, 10), (10, 60), (60, 10**6)):
        some = [one for mb, one in during if low <= mb < high]
        print(f"  {low:3} MB and more {share(some)}")
    print("\nBy batch, both agents:")
    for batch in sorted({one.batch for one in every}):
        some = [one for one in every if one.batch == batch]
        print(f"  {batch:3} {share(some)}  {'/'.join(sorted({one.when for one in some}))}")


if __name__ == "__main__":
    main()
