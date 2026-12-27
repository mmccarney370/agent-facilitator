"""Asks a model on this computer for the planner, and lets it think only as long as that helps.

In the first real try, a third of the time went into thoughts that ran up to the limit and were
then thrown away. So here:

- **Sorting and checking needs no long thought.** These calls don't think at all.
- **Everything else thinks up to a limit.** Whoever reaches it gets its own notes back, and answers
  from them without thinking any further. So nothing of that time is lost.
- **Every usable reply is kept,** for whoever stops and goes on later. The same question is not
  asked twice.

It only talks to the server that it is given, and sends nothing anywhere else.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import aiohttp

from facilitator.verify.reviewer import NoAnswer

# What is asked for, by the title of its form. All the rest thinks. A call that mends or repeats one
# of these, such as "mend open", is like the one that it belongs to.
QUICK = frozenset({
    "basics", "open", "same", "said", "able", "promises", "fit", "proof", "against", "another", "order",
    "amounts",
})  # fmt: skip
# In letters, because the server only counts tokens at the end. With 14,000, most thoughts were cut
# off, and it noticed no more than without thinking: experiments/2026-12-25-planner/real2.
THOUGHT = 36_000
REPLY = 12_000  # Letters too. The longest useful reply of the first try had about 4,300.
ATTEMPTS = 3
NOTES = """

You have thought about this already. These are your own notes. They may stop in the middle:

{notes}

Now give the answer itself, from these notes."""

Row = dict[str, Any]


class Failed(OSError):
    """The server gave up on one call. A loaded model can go bad, and then every further call
    fails, whatever the seed. Loaded afresh, it can answer the same call."""


class Local:
    """An `Ask`. `told` hears about each call, with its time."""

    def __init__(
        self, url: str, model: str, kept: Path, told: Callable[[Row], None] = lambda row: None,
        *, quick: frozenset[str] = QUICK, thought: int = THOUGHT,
    ) -> None:  # fmt: skip
        self.url, self.model, self.kept, self.told = url, model, kept, told
        self.quick, self.thought = quick, thought
        rows = kept.read_text().splitlines() if kept.exists() else []
        self.known: dict[str, Row] = {(one := json.loads(row))["key"]: one for row in rows}

    async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        title: str = schema["title"]
        thinks = title.removeprefix("mend ").removesuffix(" again") not in self.quick
        faults: list[Failed] = []
        for attempt in range(ATTEMPTS):
            again = seed + 1000 * attempt
            try:
                # Whoever thought once and gave nothing usable then answers without thinking.
                row = await self._once(prompt, schema, again, thinks and len(faults) == attempt)
                if row["cut"]:
                    told = prompt + NOTES.format(notes=row["thought"])
                    row = await self._once(told, schema, again, False)
            except Failed as fault:
                faults.append(fault)
                await self._afresh()
                continue
            if row["reply"] is not None:
                reply: dict[str, Any] = row["reply"]
                return reply
        if len(faults) == ATTEMPTS:
            raise faults[-1]  # That is the server, and not what the model knows.
        raise NoAnswer(f"no usable reply in {ATTEMPTS} attempts")

    async def _once(self, prompt: str, schema: dict[str, Any], seed: int, think: bool) -> Row:
        asked = [self.model, prompt, schema, seed, self.thought if think else 0]
        key = hashlib.sha256(json.dumps(asked, sort_keys=True).encode()).hexdigest()[:16]
        if key in self.known:
            return self.known[key]
        began = time.monotonic()
        said, thought, cut, end = await self._stream(prompt, schema, seed, think)
        try:
            found = json.loads(said)
        except json.JSONDecodeError:
            found = None
        row: Row = {
            "key": key, "asked for": schema["title"], "seed": seed, "thinks": think,
            "seconds": round(time.monotonic() - began, 1), "cut": cut,
            "ended": end.get("done_reason"), "tokens read": end.get("prompt_eval_count"),
            "tokens written": end.get("eval_count"), "thought": thought,
            "reply": found if isinstance(found, dict) else None,
            "unusable": None if isinstance(found, dict) or cut else said[:2000],
        }  # fmt: skip
        self.known[key] = row
        with os.fdopen(os.open(self.kept, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        self.told(row)
        return row

    async def _afresh(self) -> None:
        """Takes the model out of the memory. The next call loads it again."""
        body = {"model": self.model, "keep_alive": 0}
        async with aiohttp.ClientSession() as http:
            with contextlib.suppress(aiohttp.ClientError):
                async with http.post(f"{self.url}/api/generate", json=body):
                    pass

    async def _stream(
        self, prompt: str, schema: dict[str, Any], seed: int, think: bool
    ) -> tuple[str, str, bool, Row]:
        """The reply, the thoughts, whether they reached the limit, and how the server ended it."""
        body = {
            "model": self.model, "stream": True, "think": think, "format": schema,
            "messages": [{"role": "user", "content": prompt}],
            "options": {"seed": seed},
        }  # fmt: skip
        said = thought = ""
        async with (
            aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None)) as http,
            http.post(f"{self.url}/api/chat", json=body) as reply,
        ):
            if reply.status >= 500:
                raise Failed(f"the model server says: {(await reply.text())[:500]}")
            reply.raise_for_status()
            async for line in reply.content:
                part = json.loads(line)
                if "error" in part:
                    raise Failed(f"the model server says: {part['error']}")
                message = part.get("message") or {}
                said += message.get("content") or ""
                thought += message.get("thinking") or ""
                if part.get("done"):
                    return said, thought, False, part
                # Leaving ends the work on the server too.
                if think and not said and len(thought) >= self.thought:
                    return "", thought, True, {}
                if len(said) >= REPLY:
                    return said, thought, False, {"done_reason": "it ran on without an end"}
        raise Failed("the model server stopped in the middle of a reply")
