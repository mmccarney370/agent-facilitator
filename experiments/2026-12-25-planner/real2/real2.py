"""The second real try. See README.md. Asks our own model server, and nothing else.

    python real2.py trial NAME SEED QUICK...  # the plants and the chores. QUICK: calls not to think
    python real2.py chores NAME SEED THOUGHT ROUNDS QUICK...  # the chores only, with more settings
    python real2.py try                   # the four ideas, once each, with the settings of the code
    python real2.py times                 # the time of each call and each page

Every second of the card counts towards the owner's 3 hours, also a trial. After that it stops."""

from __future__ import annotations

import asyncio
import contextlib
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import aiohttp

from facilitator.planner import answers
from facilitator.planner.local import QUICK, THOUGHT, Local
from facilitator.planner.questions import ask_first, ask_more

HERE = Path(__file__).resolve().parent
URL, MODEL = "http://127.0.0.1:11435", "gemma4:12b"
MOST = 3 * 3600  # Two at first. The owner allowed a third hour on 26 December 2026.
CLOCK = HERE / "seconds-of-the-card.txt"
TRIAL = ("very-vague", "chores")
IDEAS = ("shared-costs", "contradicts-itself", "words", "games")


def idea(name: str) -> str:
    for path in (HERE / f"{name}.txt", HERE.parent / "real" / f"{name}.txt"):
        if path.exists():
            return path.read_text()
    text: str = json.loads((HERE.parent / f"{name}.json").read_text())["idea"]
    return text


async def counting(began: float, before: float) -> None:
    while True:
        spent = before + time.monotonic() - began
        CLOCK.write_text(f"{spent:.0f}\n")
        if spent >= MOST:
            print("the time is used up, so it stops here", flush=True)
            for task in asyncio.all_tasks():
                task.cancel()
        await asyncio.sleep(5)


async def one(
    name: str, folder: Path, quick: frozenset[str], seed: int, thought: int, rounds: int
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    if (folder / f"{name}.txt").exists():
        return

    def told(row: dict[str, Any]) -> None:
        how = "thinks" if row["thinks"] else "quick"
        print(f"  {row['asked for']}, {how}: {row['seconds']} s{' CUT' if row['cut'] else ''}")

    ask = Local(URL, MODEL, folder / f"{name}-calls.jsonl", told, quick=quick, thought=thought)
    print(name, flush=True)
    first = await ask_first(idea(name), ask, MODEL, seed)
    many = len(ask.known)
    (folder / f"{name}-first.txt").write_text(answers.page(first))
    whole = await ask_more(idea(name), first, ask, seed, rounds) if first.more else first
    (folder / f"{name}.json").write_text(whole.model_dump_json(indent=1) + "\n")
    (folder / f"{name}.txt").write_text(answers.page(whole))
    calls = [json.loads(row)["seconds"] for row in ask.kept.read_text().splitlines()]
    row = {
        "idea": name, "calls": len(calls), "first questions": len(first.questions),
        "seconds to them": round(sum(calls[:many])), "questions": len(whole.questions),
        "seconds in all": round(sum(calls)),
    }  # fmt: skip
    with (folder / "times.jsonl").open("a") as file:
        file.write(json.dumps(row) + "\n")
    print(json.dumps(row), flush=True)


async def run(
    names: tuple[str, ...], folder: Path, quick: frozenset[str], seed: int = 1,
    thought: int = THOUGHT, rounds: int = 1,
) -> None:  # fmt: skip
    before = float(CLOCK.read_text()) if CLOCK.exists() else 0.0
    counter = asyncio.create_task(counting(time.monotonic(), before))
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None)) as http:
        load: dict[str, Any] = {"model": MODEL}
        try:
            async with http.post(f"{URL}/api/generate", json=load) as reply:
                reply.raise_for_status()
            for name in names:
                await one(name, folder, quick, seed, thought, rounds)
        finally:
            counter.cancel()
            with contextlib.suppress(aiohttp.ClientError):  # The card is free again.
                async with http.post(f"{URL}/api/generate", json=load | {"keep_alive": 0}):
                    pass


def times() -> None:
    for path in sorted(HERE.glob("**/times.jsonl")):
        print(path.parent.name)
        for line in path.read_text().splitlines():
            row = json.loads(line)
            print(f"  {row}")
            calls = (path.parent / f"{row['idea']}-calls.jsonl").read_text().splitlines()
            by: dict[str, list[str]] = {}
            for call in map(json.loads, calls):
                how = "*" * call["thinks"] + "!" * call["cut"]
                by.setdefault(call["asked for"], []).append(f"{call['seconds']:.0f}{how}")
            print("    " + "; ".join(f"{what} {', '.join(some)}" for what, some in by.items()))
            print(f"    {dict(Counter('thinks' if json.loads(c)['thinks'] else 'quick' for c in calls))}")  # noqa: E501  # fmt: skip


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["trial", name, seed, *quick]:
            asyncio.run(run(TRIAL, HERE / f"trial-{name}", frozenset(quick), int(seed)))
        case ["chores", name, seed, thought, rounds, *quick]:
            asyncio.run(run(("chores",), HERE / f"trial-{name}", frozenset(quick), int(seed),
                            int(thought), int(rounds)))  # fmt: skip
        case ["try"]:
            asyncio.run(run(IDEAS, HERE / "gemma4", QUICK))
        case ["times"]:
            times()
        case _:
            raise SystemExit(__doc__)
