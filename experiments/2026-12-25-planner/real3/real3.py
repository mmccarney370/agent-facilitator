"""The third real try. See README.md. Asks our own model server, and nothing else.

    python real3.py trial    # an old idea, to find faults of ours. It is not counted
    python real3.py try      # the four new ideas, one after the other, as long as there is time
    python real3.py claude   # one fresh Claude session does the four ideas, without the card
    python real3.py blind    # the two pages for the owner, in random order. Says no names
    python real3.py shuffle FOLDER  # all pages under random names, for the counting
    python real3.py count FOLDER    # a fresh Claude session counts them, without the names
    python real3.py times    # the time of each call and each page

Every second of the card counts towards the one hour that is left, also in the trial."""

from __future__ import annotations

import asyncio
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "real2"))

import compare  # noqa: E402
import real2  # noqa: E402

from facilitator.planner import screen  # noqa: E402
from facilitator.planner.local import QUICK  # noqa: E402
from facilitator.planner.questions import Batch  # noqa: E402

real2.HERE, real2.CLOCK, real2.MOST = HERE, HERE / "seconds-of-the-card.txt", 3600
IDEAS = ("pocket-money", "running", "recipes", "choir")
NEEDS = 15 * 60  # A page took 7 to 11 minutes the last time, and more is asked now.


def idea(name: str) -> str:
    here = HERE / f"{name}.txt"
    return (here if here.exists() else HERE.parent / "real2" / f"{name}.txt").read_text()


real2.idea, real2.IDEAS = idea, IDEAS
# Fixed before any model has read it, so that nobody can choose a pair that suits.
PAIR = "pocket-money"
BLIND = Path.home() / ".local/share/agent-facilitator/blind-pages"


def blind(out: Path = BLIND) -> None:
    """Both pages of one idea in the same layout. Only a file knows which is whose."""
    out.mkdir(parents=True)  # Never a second time: then somebody could wait for an order.
    who = ["gemma4", "claude"]
    random.SystemRandom().shuffle(who)
    for number, name in enumerate(who, 1):
        batch = Batch.model_validate_json((HERE / name / f"{PAIR}.json").read_text())
        page = screen.as_html(screen.screen(batch), f"Page {number}")
        (out / f"Page {number}.html").write_text(page)
    key = out / "key.json"
    key.touch(mode=0o600)
    key.write_text(json.dumps({f"Page {n}": name for n, name in enumerate(who, 1)}))
    print(f"the two pages are in {out}")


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
        case ["claude"]:
            asyncio.run(compare.ask(HERE / "claude"))
        case ["blind"]:
            blind()
        case ["shuffle", folder]:
            compare.shuffle(Path(folder), [HERE / "claude", HERE / "gemma4"])
        case ["count", folder]:
            asyncio.run(compare.count(Path(folder), HERE))
        case ["times"]:
            real2.times()
        case _:
            raise SystemExit(__doc__)
