"""Lets a real local model ask its questions about four ideas. A look, and no score.

    python experiments/2026-12-25-planner/real/real.py gemma4:12b
    python experiments/2026-12-25-planner/real/real.py times      # how long each call took

It goes on where it was stopped, and never runs longer than three hours in all, for all models
together. Run it with `hours.py`, so that it gives way to other work on the computer.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import aiohttp

from facilitator.planner import answers
from facilitator.planner.questions import ask_about
from facilitator.verify.reviewer import NoAnswer

HERE = Path(__file__).resolve().parent
URL = "http://127.0.0.1:11435"  # Our own server, as in the sealed tries.
MODELS = ("gemma4:12b", "qwen3.5:9b")  # The two of the tries. Never the verifier's.
CONTEXT = 65536
LONGEST = 12_000  # Tokens of one reply, with what the model thinks before it.
ATTEMPTS = 3
MOST = 3 * 3600  # Seconds of the card, which the owner allowed.
IDEAS = ("very-vague", "contradicts-itself", "chores", "shared-costs")


def idea(name: str) -> str:
    casual = HERE / f"{name}.txt"
    if casual.exists():
        return casual.read_text()
    text: str = json.loads((HERE.parent / f"{name}.json").read_text())["idea"]
    return text


class Clock:
    """Counts all the time that this has run, also of a run that was killed."""

    def __init__(self, path: Path) -> None:
        self.path, self.began = path, time.monotonic()
        self.before = float(path.read_text()) if path.exists() else 0.0

    def spent(self) -> float:
        return self.before + time.monotonic() - self.began

    async def tick(self) -> None:
        while True:
            self.path.write_text(f"{self.spent():.0f}\n")
            await asyncio.sleep(5)


class Real:
    """Asks the model, and keeps each reply with its time. What it was asked before is not asked
    again."""

    def __init__(self, http: aiohttp.ClientSession, model: str, name: str, clock: Clock) -> None:
        self.http, self.model, self.clock = http, model, clock
        self.path = HERE / model.partition(":")[0] / f"{name}-calls.jsonl"
        self.path.parent.mkdir(exist_ok=True)
        rows = self.path.read_text().splitlines() if self.path.exists() else []
        self.kept: dict[str, dict[str, Any]] = {(one := json.loads(r))["key"]: one for r in rows}

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        for attempt in range(ATTEMPTS):
            row = await self.once(prompt, schema, seed + 1000 * attempt)
            if row["reply"] is not None:
                reply: dict[str, Any] = row["reply"]
                return reply
        raise NoAnswer(f"no usable reply in {ATTEMPTS} attempts")

    async def once(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        asked = json.dumps([self.model, prompt, schema, seed], sort_keys=True)
        key = hashlib.sha256(asked.encode()).hexdigest()[:16]
        if key in self.kept:
            return self.kept[key]
        left = MOST - self.clock.spent()
        if left <= 0:
            raise SystemExit("three hours are used up, so it stops here")
        body = {
            "model": self.model, "stream": False, "format": schema,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"seed": seed, "num_predict": LONGEST},
        }  # fmt: skip
        began = time.monotonic()
        try:
            async with asyncio.timeout(left):
                async with self.http.post(f"{URL}/api/chat", json=body) as reply:
                    reply.raise_for_status()
                    got = await reply.json()
        except TimeoutError:
            raise SystemExit("three hours are used up, so it stops here") from None
        text = got["message"]["content"]
        found = None
        with contextlib.suppress(json.JSONDecodeError):
            found = json.loads(text)
        row = {
            "key": key, "asked for": schema["title"], "seed": seed,
            "seconds": round(time.monotonic() - began, 1),
            "loading": round(got.get("load_duration", 0) / 1e9, 1),
            "tokens read": got.get("prompt_eval_count", 0),
            "tokens written": got.get("eval_count", 0),
            "thought": len(got["message"].get("thinking") or ""), "ended": got.get("done_reason"),
            "reply": found if isinstance(found, dict) else None,
            "unusable": None if isinstance(found, dict) else text[:2000],
        }  # fmt: skip
        self.kept[key] = row
        with self.path.open("a") as file:
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(
            f"  {row['asked for']}: {row['seconds']} s, {row['tokens written']} tokens", flush=True
        )
        return row


async def run(model: str) -> None:
    if model not in MODELS:
        raise SystemExit(f"only these two: {', '.join(MODELS)}")
    clock = Clock(HERE / "seconds-of-the-card.txt")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None)) as http:
        ticking = asyncio.create_task(clock.tick())
        try:
            async with http.post(f"{URL}/api/generate", json={"model": model}) as reply:
                reply.raise_for_status()
            async with http.get(f"{URL}/api/ps") as reply:
                loaded = (await reply.json())["models"]
            size = next(one["context_length"] for one in loaded if one["name"] == model)
            if size != CONTEXT:
                raise SystemExit(f"the server gives {size} tokens of context, and not {CONTEXT}")
            for name in IDEAS:
                ask = Real(http, model, name, clock)
                page = ask.path.with_name(f"{name}.txt")
                if page.exists():
                    continue
                print(f"{model}: {name}", flush=True)
                batch = await ask_about(idea(name), ask, model)
                page.with_suffix(".json").write_text(batch.model_dump_json(indent=1) + "\n")
                page.write_text(answers.page(batch))
        finally:
            ticking.cancel()
            clock.path.write_text(f"{clock.spent():.0f}\n")
            with contextlib.suppress(aiohttp.ClientError):  # The card is free again.
                async with http.post(f"{URL}/api/generate", json={"model": model, "keep_alive": 0}):
                    pass


def times() -> None:
    for path in sorted(HERE.glob("*/*-calls.jsonl")):
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        by: dict[str, list[float]] = defaultdict(list)
        for row in rows:
            by[row["asked for"]].append(row["seconds"])
        total = sum(map(sum, by.values()))
        lost = sum(row["reply"] is None for row in rows)
        name = path.name.removesuffix("-calls.jsonl")
        print(
            f"{path.parent.name}, {name}: {len(rows)} calls, {total / 60:.1f} minutes, "
            f"{total / len(rows):.0f} s each, {lost} without a usable reply"
        )
        for what, some in by.items():
            print(f"    {what}: " + ", ".join(f"{one:.0f}" for one in some) + " s")


if __name__ == "__main__":
    if sys.argv[1:] == ["times"]:
        times()
    elif len(sys.argv) == 2:
        asyncio.run(run(sys.argv[1]))
    else:
        raise SystemExit(__doc__)
