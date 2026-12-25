"""Where do the questions to the model go, and could code leave some pairs of lines out?

It counts them in the three scripted examples. No model is asked, so it says nothing about time.

python experiments/2026-12-25-planner/calls.py
"""

from __future__ import annotations

import asyncio
import re
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from typing import Any
from unittest import mock

import show

from facilitator.planner import gaps
from facilitator.planner.lines import Line
from facilitator.planner.scripted import Scripted

BEFORE = {"shared-costs": 93, "very-vague": 39, "contradicts-itself": 35}  # Until 9b441d6.
STOP = set(
    "a an the it its of for to in on at and or if is are be you your that this with who what how "
    "much each one after other than then can says say was not no from by as so do does which into "
    "also only up".split()
)
SHARED = {
    "amount": r"amount|cost|bill|pay|paid|owe|cent|round|divid|part|share|money|sum",
    "date": r"date|day|later|join|before|after|early",
    "person": r"somebody|person|people|who|everybody|name|they|left out",
    "currency": r"currenc|rate|convert",
}


def words(text: str) -> set[str]:
    found = re.findall(r"[a-z]+", text.lower())
    return {re.sub(r"(ies|es|s|ed|ing)$", "", word) for word in found if word not in STOP}


def things(text: str) -> set[str]:
    return {name for name, sign in SHARED.items() if re.search(sign, text.lower())}


FILTERS: dict[str, Callable[[str, str], bool]] = {
    "a word": lambda a, b: bool(words(a) & words(b)),
    "a word other than cost and trip": lambda a, b: bool((words(a) & words(b)) - {"cost", "trip"}),
    "an amount, a date, a person or a currency": lambda a, b: bool(things(a) & things(b)),
    "two of these four": lambda a, b: len(things(a) & things(b)) > 1,
}


async def main() -> None:
    asked = Counter[str]()
    pairs, cases = set[frozenset[str]](), dict[frozenset[str], str]()
    looked = gaps.cases

    class Counted(Scripted):
        async def __call__(self, prompt: str, schema: dict[str, Any], seed: int) -> Any:
            asked[schema["title"]] += 1
            return await super().__call__(prompt, schema, seed)

    async def noted(
        lines: Sequence[Line],
        ask: Any,
        seed: int = 0,
        seen: gaps.Seen | None = None,
        rounding: bool = True,
    ) -> tuple[list[str], list[str]]:
        seen = gaps.Seen() if seen is None else seen
        said = await looked(lines, ask, seed, seen, rounding)
        texts = [one.text for one in lines]
        pairs.update(frozenset((a, b)) for n, a in enumerate(texts) for b in texts[n + 1 :])
        cases.update({pair: case for pair, case in seen.found.items() if case})
        return said

    for name, before in BEFORE.items():
        for kept_so_far in (asked, pairs, cases):
            kept_so_far.clear()
        with mock.patch.object(show, "Scripted", Counted), mock.patch.object(gaps, "cases", noted):
            await show.pages(name)
        print(f"{name}: {asked.total()} questions to the model, {before} before")
        by = defaultdict(list)
        for title, many in asked.items():
            by[many].append(title)
        for many in sorted(by, reverse=True):
            print(f"  {many:3} each: {', '.join(sorted(by[many]))}")
        if not cases:
            continue
        print(f"\n  {len(pairs)} different pairs, and {len(cases)} of them leave a case open.")
        print("  If code only kept the pairs that share ...")
        for what, keep in FILTERS.items():
            kept = sum(keep(*sorted(pair)) for pair in pairs)
            found = sum(keep(*sorted(pair)) for pair in cases)
            print(f"    {what:42} {kept:3} pairs, {found} of {len(cases)} cases")
        print()


if __name__ == "__main__":
    asyncio.run(main())
