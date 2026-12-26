"""Asks one call again, with numbers that are there only once. See "A fault" in README.md.

    python once_more.py FOLDER...   # with the saved calls of a try or a trial

Everything else comes from the saved replies. It prints each question that would be taken off the
page because the idea answers it, before and now, and the words that are said to answer it."""

from __future__ import annotations

import asyncio
import json
import re
import sys
from pathlib import Path
from typing import Any

import aiohttp
import real2

from facilitator.planner.local import Local
from facilitator.planner.questions import ask_about
from facilitator.verify.reviewer import NoAnswer

Row = dict[str, Any]


class Again(Local):
    """The saved replies in their order. Only the call "said" goes to the model once more."""

    def __init__(self, rows: list[Row], kept: Path) -> None:
        super().__init__(real2.URL, real2.MODEL, kept)
        self.left = [row for row in rows if row["reply"] is not None]

    async def __call__(self, prompt: str, schema: Row, seed: int) -> Row:
        if schema["title"] == "said":
            return await super().__call__(prompt, schema, seed)
        for row in self.left:
            if row["asked for"] == schema["title"]:
                self.left.remove(row)
                reply: Row = row["reply"]
                return reply
        raise NoAnswer("it was never asked")


async def main(folders: list[Path]) -> None:
    before = now = 0
    for folder in folders:
        for path in sorted(folder.glob("*-calls.jsonl")):
            name = path.name.removesuffix("-calls.jsonl")
            rows = [json.loads(line) for line in path.read_text().splitlines()]
            old = json.loads((folder / f"{name}.json").read_text())
            digit = re.search(r"\d$", folder.name)
            ask = Again(rows, folder / f"{name}-numbers.jsonl")
            new = await ask_about(real2.idea(name), ask, "again", int(digit[0]) if digit else 1)
            print(f"{folder.name} {name}")
            for one in old["answered"]:
                print(f"  before: {one['text']} <- {one['why']}")
            for one in new.answered:
                print(f"  now:    {one.text} <- {one.why}")
            before, now = before + len(old["answered"]), now + len(new.answered)
    print(f"taken off the page: {before} before, {now} now")
    async with aiohttp.ClientSession() as http:  # The card is free again.
        load = {"model": real2.MODEL, "keep_alive": 0}
        async with http.post(f"{real2.URL}/api/generate", json=load):
            pass


if __name__ == "__main__":
    asyncio.run(main([Path(one) for one in sys.argv[1:]]))
