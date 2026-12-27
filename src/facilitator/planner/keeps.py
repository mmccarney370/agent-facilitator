"""What an answer to a question would give up of what the owner wrote.

A model looks at each answer with every sentence of the owner's. The form has a place for each pair,
so none can be left out. Plain code does the rest: only the owner's real words count, and a
suggestion is only changed for one that gives up less.

What code can't do: see a loss that the model doesn't see.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, NamedTuple

from facilitator.planner import wording as w
from facilitator.planner.idea import Part, Quote, Statement, quoted, shown

KEPT = ("kept", "in part", "given up", "not about it")
AT_ONCE = 25  # So many sentences in one form. A longer idea is looked at in several parts.


class Loss(Part):
    """What the owner wrote, and no longer gets with this answer."""

    option: int
    quote: Quote
    what: str = ""  # In the model's words.
    part: bool = False  # Only a part of it is lost.


class Lost(NamedTuple):
    quote: Quote
    what: str
    part: bool


Weight = tuple[int, int]


def weight(lost: Sequence[Lost]) -> Weight:
    """How many sentences are given up, and how many in part. The smaller, the better."""
    places = {one.quote.source for one in lost if not one.part}
    return len(places), len({one.quote.source for one in lost if one.part} - places)


def places(said: Sequence[Statement]) -> list[int]:
    """The numbers of all that still counts and that the owner said themselves."""
    return [
        n
        for n, one in enumerate(said, 1)
        if not one.replaced_by and one.whose != "suggestion"
    ]  # fmt: skip


def form(answers: int, some: Sequence[int]) -> dict[str, Any]:
    each = w.row({str(n): {"type": "string", "enum": list(KEPT)} for n in some})
    lost = {"type": "array", "items": w.row({"number": w.NUMBER, "words": w.TEXT, "what": w.TEXT})}
    one = w.row({"each": each, "lost": lost})
    return {"title": "against", **w.row({str(n): one for n in range(1, answers + 1)})}


def lost_of(row: Any, said: Sequence[Statement], some: Sequence[int]) -> list[Lost] | None:
    """What one answer gives up, or None if the reply can't be used."""
    if not isinstance(row, dict) or not isinstance(each := row.get("each"), dict):
        return None
    if any(each.get(str(n)) not in KEPT for n in some):
        return None
    listed, found = row.get("lost"), dict[int, Lost]()
    for one in listed if isinstance(listed, list) else ():
        quote = quoted(one, said)
        number = one["number"] if quote else 0
        if quote and number in some and number not in found:
            # "Kept", and then something that is lost: it is at least not kept as a whole.
            part = each[str(number)] != "given up"
            found[number] = Lost(quote, shown(str(one.get("what", ""))), part)
    for n in some:
        if each[str(n)] in ("in part", "given up") and n not in found:
            whole = Quote(source=said[n - 1].source, words=said[n - 1].words)
            found[n] = Lost(whole, "", each[str(n)] == "in part")
    return [found[n] for n in sorted(found)]


def told(lost: Sequence[Lost], said: Sequence[Statement]) -> str:
    """For the model: what an answer gives up, with the numbers that it knows."""
    number = {one.source: n for n, one in enumerate(said, 1)}
    return "; ".join(
        f"{'gives up a part of' if one.part else 'gives up'} {number[one.quote.source]}: "
        f'"{one.quote.words}"' + (f" ({one.what})" if one.what else "")
        for one in lost
    )


def by_option(options: Sequence[str], lost: Mapping[str, Sequence[Lost]]) -> tuple[Loss, ...]:
    return tuple(
        Loss(option=n, quote=one.quote, what=one.what, part=one.part)
        for n, text in enumerate(options, 1)
        for one in lost.get(text, ())
    )
