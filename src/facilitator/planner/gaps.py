"""Looks at the lines of a charter for what each one alone doesn't show.

- **Each line with each other one.** Two lines can both be right and still leave a case open. Code
  counts the pairs and asks again for those that got no reply. What is still missing is named.
- **What doesn't come out even.** A line that calculates has to say when it is rounded and what
  still adds up. One that the model doesn't clear counts as open.
- **The most and the least.** "As few as possible" only counts with the size up to which it surely
  holds, and a test against trying every way. Otherwise the line is marked.
- **What always has to hold,** whatever is done in whatever order.

What code can't do: notice a case that the model does not see.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from facilitator.planner import wording as w
from facilitator.planner.idea import plain, shown
from facilitator.planner.lines import Limit, Line, listed
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

MOST = re.compile(
    r"\bas (?:\w+ )?\w+(?: \w+)? as possible\b|\b(?:fewest|shortest|longest|smallest|largest"
    r"|biggest|cheapest|fastest|best|optimal|minimum|maximum)\b|(?<!at )\b(?:least|most)\b",
    re.IGNORECASE,
)
_UNEVEN = re.compile(
    r"\b(?:convert\w*|divid\w*|shar(?:e|es|ed|ing)|split\w*|percent\w*|rates?|average\w*|interest"
    r"|tax\w*|discount\w*|half|halves|currenc\w+|per (?:day|week|month|year|person|hour))\b|%",
    re.IGNORECASE,
)
NOT_ROUNDED = "Nothing says when the result is rounded, how, and what still has to add up exactly."


@dataclass
class Seen:
    """The pairs of lines that were looked at, by their texts."""

    found: dict[frozenset[str], str] = field(default_factory=dict)  # The open case, or nothing.
    # Pairs that ever left a case open. An answer or a suggestion of ours may have settled it, and
    # a later draft may be without that. So each draft looks at them again. Otherwise the case
    # would be gone, and nobody would know.
    once: set[frozenset[str]] = field(default_factory=set)

    def forget(self) -> None:
        for pair in self.once:
            self.found.pop(pair, None)


def _rows(reply: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return [row for row in rows_of(reply, key) if isinstance(row, dict)]


def paired(lines: Sequence[Line], seen: Seen) -> int:
    """How many different pairs of these lines were looked at."""
    texts = [one.text for one in lines]
    return sum(
        frozenset((one, two)) in seen.found for n, one in enumerate(texts) for two in texts[n + 1 :]
    )


async def _pairs(lines: Sequence[Line], ask: Ask, seed: int, seen: Seen) -> int:
    """Fill `seen` for every pair of these lines. Returns how many got no reply.

    Each time it takes the line with the most pairs that are still open. So a line that is new is
    looked at with all the others at once, and the others are not asked about it one by one.
    """
    form = w.rows("pairs", **w.PAIRS_FORM)

    def left() -> set[frozenset[int]]:
        texts = [one.text for one in lines]
        return {
            frozenset((n, m))
            for n in range(len(lines))
            for m in range(n + 1, len(lines))
            if frozenset((texts[n], texts[m])) not in seen.found
        }

    for again in range(2):
        pairs = left()
        while pairs:
            many = Counter(n for pair in pairs for n in pair)
            most = min(many, key=lambda n: (-many[n], n))
            others = sorted(m for pair in pairs if most in pair for m in pair - {most})
            pairs = {pair for pair in pairs if most not in pair}
            one = lines[most]
            prompt = w.PAIRS.format(
                one=one.text,
                others="\n".join(f"{m + 1}. {lines[m].text}" for m in others),
                known="\n".join(f"- {two.text}" for two in lines if two is not one),
            )
            try:
                rows = _rows(await ask(prompt, form, seed + again), "pairs")
            except NoAnswer:
                continue
            for row in rows:
                number, case = row.get("number"), shown(str(row.get("case", "")))
                if not isinstance(number, int) or number - 1 not in others:
                    continue
                # "There is one", without saying which, is no reply.
                if row.get("open") is False or (row.get("open") is True and case):
                    key = frozenset((one.text, lines[number - 1].text))
                    seen.found[key] = case if row["open"] else ""
                    if row["open"]:
                        seen.once.add(key)
    return len(left())


async def _uneven(lines: Sequence[Line], ask: Ask, seed: int) -> list[str]:
    stars = [n for n, one in enumerate(lines) if _UNEVEN.search(one.text)]
    if not lines:
        return []
    form = w.rows("rounding", **w.ROUNDING_FORM)
    prompt = w.ROUNDING.format(listed=listed(lines, stars))
    try:
        rows = _rows(await ask(prompt, form, seed), "lines")
    except NoAnswer:
        rows = []
    found, left = list[str](), set(stars)
    for row in rows:
        number, case = row.get("number"), shown(str(row.get("case", "")))
        if not isinstance(number, int) or not 1 <= number <= len(lines):
            continue
        if row.get("settled") is True:
            left.discard(number - 1)
        elif row.get("settled") is False and case:
            left.discard(number - 1)
            found.append(case)
    if left:
        found.append(NOT_ROUNDED + " " + " ".join(f'"{lines[n].text}"' for n in sorted(left)))
    return found


async def cases(
    lines: Sequence[Line],
    ask: Ask,
    seed: int = 0,
    seen: Seen | None = None,
    rounding: bool = True,
) -> tuple[list[str], list[str]]:
    """The cases that these lines leave open, and what could not be looked for."""
    seen = Seen() if seen is None else seen
    for pair in [pair for pair, case in seen.found.items() if case]:
        del seen.found[pair]  # An answer may have settled it since. What was no case stays none.
    missed = await _pairs(lines, ask, seed, seen)
    texts = [one.text for one in lines]
    found = [
        case
        for n, one in enumerate(texts)
        for two in texts[n + 1 :]
        if (case := seen.found.get(frozenset((one, two)), ""))
    ]
    found += await _uneven(lines, ask, seed) if rounding else []
    many = len(lines) * (len(lines) - 1) // 2
    lost = [f"cases that {missed} of {many} pairs of lines leave open"] if missed else []
    return list({plain(one): one for one in found}.values()), lost


async def limits(lines: list[Line], ask: Ask, seed: int = 0) -> None:
    """Says for each promise of the most or the least how far it holds, or marks the line."""
    stars = [n for n, one in enumerate(lines) if MOST.search(one.text)]
    if not lines:
        return
    try:
        prompt = w.LIMITS.format(listed=listed(lines, stars))
        rows = _rows(await ask(prompt, w.rows("limits", **w.LIMITS_FORM), seed), "lines")
    except NoAnswer:
        rows = []
    found: dict[int, Limit | None] = {n: None for n in stars}
    for row in rows:
        number = row.get("number")
        if not isinstance(number, int) or not 1 <= number <= len(lines):
            continue
        if row.get("most") is False:
            found.pop(number - 1, None)
        elif row.get("most") is True:
            said = {key: shown(str(row.get(key, ""))) for key in ("within", "beyond", "test")}
            sure = all(said.values()) and re.search(r"\d", said["within"])
            found[number - 1] = Limit(**said) if sure else None
    for n, limit in found.items():
        lines[n] = lines[n].model_copy(update={"limit": limit, "endless": limit is None})


async def always(lines: Sequence[Line], ask: Ask, seed: int = 0) -> list[Line] | None:
    """What has to hold after everything that anybody does. None if the model did not reply."""
    if not lines:
        return []
    try:
        prompt = w.ALWAYS.format(listed=listed(lines))
        rows = _rows(await ask(prompt, w.rows("always", **w.ALWAYS_FORM), seed), "rules")
    except NoAnswer:
        return None
    found = list[Line]()
    for row in rows:
        text, numbers = shown(str(row.get("text", ""))), row.get("lines")
        rests = [
            lines[n - 1].text
            for n in dict.fromkeys(numbers if isinstance(numbers, list) else [])
            if isinstance(n, int) and 1 <= n <= len(lines)
        ]
        if plain(text) and rests:
            test = shown(str(row.get("test", "")))
            found.append(Line(group="always", text=text, example=test, follows=tuple(rests)))
    return found
