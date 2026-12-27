"""The third real try. See README.md. Asks our own model server, and nothing else.

    python real3.py trial    # an old idea, to find faults of ours. It is not counted
    python real3.py try      # the four new ideas, one after the other, as long as there is time
    python real3.py times    # the time of each call and each page

Every second of the card counts towards the one hour that is left, also in the trial."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "real2"))

import real2  # noqa: E402

from facilitator.planner.local import QUICK  # noqa: E402

real2.HERE, real2.CLOCK, real2.MOST = HERE, HERE / "seconds-of-the-card.txt", 3600
IDEAS = ("pocket-money", "running", "recipes", "choir")
NEEDS = 15 * 60  # A page took 7 to 11 minutes the last time, and more is asked now.


def idea(name: str) -> str:
    here = HERE / f"{name}.txt"
    return (here if here.exists() else HERE.parent / "real2" / f"{name}.txt").read_text()


real2.idea = idea


def left() -> float:
    used = float(real2.CLOCK.read_text()) if real2.CLOCK.exists() else 0.0
    return real2.MOST - used


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["trial"]:
            asyncio.run(real2.run(("words",), HERE / "trial", QUICK))
        case ["try"]:
            for name in IDEAS:
                if left() < NEEDS:
                    print(f"{name} is not begun: only {left():.0f} seconds are left")
                    continue
                asyncio.run(real2.run((name,), HERE / "gemma4", QUICK))
        case ["times"]:
            real2.times()
        case _:
            raise SystemExit(__doc__)
