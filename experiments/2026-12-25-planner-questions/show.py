"""Prints the pages of the scripted ideas, or of those that are named.

No model is asked. The replies were written beforehand and lie next to the idea.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from facilitator.planner.answers import page
from facilitator.planner.questions import SCRIPTED, Batch, ask_about

HERE = Path(__file__).parent
NAMES = ("shared-costs", "very-vague", "contradicts-itself")


def batch(name: str) -> Batch:
    script = json.loads((HERE / f"{name}.json").read_text())

    async def ask(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        reply: dict[str, Any] = script["replies"][schema["title"]]
        return reply

    return asyncio.run(ask_about(script["idea"], ask, SCRIPTED))


if __name__ == "__main__":
    for name in sys.argv[1:] or NAMES:
        print(page(batch(name)))
