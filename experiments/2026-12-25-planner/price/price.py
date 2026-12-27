"""What one idea would cost with a Claude model, from the first question to the signed steps.

    python experiments/2026-12-25-planner/price/price.py

It asks no model, needs no key and spends nothing. See README.md for what is measured and what is a
guess."""

from __future__ import annotations

import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import show  # noqa: E402

from facilitator.planner.scripted import Scripted  # noqa: E402

# Dollars for a million tokens, read and written. The list of 26 December 2026.
PRICES = {"Opus 5.6": (4, 20), "Sonnet 5.6": (2, 10), "Haiku 5.5": (0.10, 0.50)}
CHARACTERS = 3.02  # For one token, over the 63 questions of the comparison.
FORM = "\n\nReply with one JSON object that fits this JSON schema, and with nothing else:\n{schema}"
# Tokens written for what the comparison didn't ask: at least, probably, at most. Our guess.
GUESSED = {
    "against": (330, 600, 1500), "fit again": (330, 600, 1500), "clash": (330, 600, 1500),
    "pairs": (600, 1500, 3000), "order": (100, 400, 1000), "amounts": (200, 600, 1500),
    "opened": (500, 750, 1500), "charter": (2500, 4500, 7000), "charter again": (1500, 3000, 6000),
    "rounding": (200, 500, 1500), "cases": (1000, 2000, 4000), "added": (500, 1000, 2500),
    "limits": (500, 1000, 2500), "always": (300, 700, 2000), "steps": (4000, 7000, 12000),
    "mend missing": (300, 500, 1000), "mend clash": (300, 500, 1000), "between": (500, 1200, 3000),
}  # fmt: skip


def measured() -> dict[str, tuple[float, float, float]]:
    written = defaultdict(list)
    for one in json.loads((HERE / "sizes.json").read_text()):
        written[one["asked for"]].append(one["written"])
    return {kind: (min(all_), mean(all_), max(all_)) for kind, all_ in written.items()}


async def sizes(name: str) -> list[tuple[str, float, float]]:
    """Each question of the scripted run: its kind, and the tokens of it and of its reply."""
    asked = []

    class Counted(Scripted):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> Any:
            reply = await super().__call__(prompt, schema, seed)
            whole = prompt + FORM.format(schema=json.dumps(schema))
            said = json.dumps(reply, ensure_ascii=False)
            asked.append((schema["title"], len(whole) / CHARACTERS, len(said) / CHARACTERS))
            return reply

    show.Scripted = Counted  # type: ignore[attr-defined]
    await show.pages(name)
    return asked


async def main() -> None:
    writes = GUESSED | measured()
    for name in ("shared-costs", "contradicts-itself", "very-vague"):
        asked = await sizes(name)
        read = sum(one[1] for one in asked)
        written = [sum(max(writes[kind][i], said) for kind, _, said in asked) for i in range(3)]
        print(f"{name}: {len(asked)} questions, {read:,.0f} tokens read, "
              f"{' / '.join(f'{one:,.0f}' for one in written)} written")  # fmt: skip
        for model, (into, out) in PRICES.items():
            low, middle, high = ((read * into + one * out) / 1e6 for one in written)
            print(f"  {model:<11} ${middle:.2f}  (${low:.2f} to ${high:.2f})")


if __name__ == "__main__":
    asyncio.run(main())
