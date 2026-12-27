"""The lines of the charter, as a model writes them and as code checks them.

They are written for the first time before the second batch, to see where two of them leave a case
open, and again when all answers are known.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Literal

from facilitator.planner import wording as w
from facilitator.planner.idea import Part, Quote, Statement, left_out, plain, quoted, shown
from facilitator.planner.questions import NotAsked, numbered, opened
from facilitator.planner.talk import Talk
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

# "decide" is a suggestion of ours that changes what comes out, and that we never asked about.
Group = Literal["decide", "yours", "promise", "ours", "always"]
_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")


class Limit(Part):
    """How far a promise of the most or the least surely holds, and how that is shown."""

    within: str
    beyond: str
    test: str


class Line(Part):
    number: int = 0
    group: Group
    text: str
    example: str = ""  # How the owner could see that it is met. Empty: not checked.
    sources: tuple[Quote, ...] = ()  # Empty only if the owner wrote the line, or if it follows.
    follows: tuple[str, ...] = ()  # The lines that something which always holds rests on.
    added: tuple[str, ...] = ()  # Words that the owner never said.
    limit: Limit | None = None
    endless: bool = False  # It promises the most or the least, and nobody says how far.
    beyond: str = ""  # What it needs that the tool can't build yet.
    wrong: tuple[str, ...] = ()  # Numbers in its example or its tests that don't come out.

    @property
    def places(self) -> set[str]:
        return {quote.source for quote in self.sources}

    @property
    def turned(self) -> str:
        """A "not" of the owner's that the model left out of what the line rests on."""
        return left_out(self.sources)


def line(row: object, said: Sequence[Statement]) -> Line | str:
    """A line that can be shown to the owner, or what is wrong with it."""
    if not isinstance(row, dict) or not isinstance(row.get("from"), list):
        return "it is not in the form that was asked for"
    text, example = shown(str(row.get("text", ""))), shown(str(row.get("example", "")))
    if not plain(text):
        return "it says nothing"
    if len(text.split()) > 45 or len(example.split()) > 65:
        return "it is too long to be read easily"
    if not row["from"]:
        return "it does not say where it comes from"
    real = tuple(quote for one in row["from"] if (quote := quoted(one, said)))
    if len(real) < len(row["from"]):
        return "it names words that are not in that place"
    by = {one.source: one for one in said}
    named = {one.source for one in real}
    for one in real:
        settled = by[one.source].replaced_by
        if settled and settled not in named:
            return f"it rests on a sentence that your answer to question {settled[1:]} replaced"
    # One suggestion is enough: the owner has not chosen what the line says.
    ours = any(by[source].whose == "suggestion" for source in named)
    known = " ".join(f"{by[source].words} {by[source].asked}" for source in named)
    numbers = set(_NUMBER.findall(known))
    added = tuple(dict.fromkeys(n for n in _NUMBER.findall(text) if n not in numbers))
    return Line(
        group="ours" if ours else "yours", text=text, example=example, sources=real, added=added
    )


def _by_itself(one: Statement) -> Line:
    """An answer that no line rests on, in the words of the question and the answer."""
    return Line(
        group="ours" if one.whose == "suggestion" else "yours",
        text=f"{one.asked} {one.words}",
        sources=(Quote(source=one.source, words=one.words),),
    )


def _fault(one: Line | str) -> str:
    if isinstance(one, str) or not one.turned:
        return one if isinstance(one, str) else ""
    return f'it quotes their words without the "{one.turned}" that belongs to them'


async def _once_more(
    rows: list[object], said: Sequence[Statement], ask: Ask, seed: int
) -> list[tuple[object, Line | str]]:
    """Each row with its line, or its fault. What has one is asked for once more."""
    made = [(row, line(row, said)) for row in rows]
    faults = {n: fault for n, (_, one) in enumerate(made) if (fault := _fault(one))}
    if not faults:
        return made
    listed = "\n\n".join(
        f"{n}. {json.dumps(made[place][0], ensure_ascii=False)}\nThe fault: {fault}."
        for n, (place, fault) in enumerate(faults.items(), 1)
    )
    prompt = w.CHARTER_AGAIN.format(said=numbered(said), open="", broken=listed)
    try:
        reply = await ask(prompt, w.rows("charter again", **w.CHARTER_FORM), seed)
        again = rows_of(reply, "lines")
    except NoAnswer:
        return made
    # With one missing, nobody can say which belongs to which.
    for place, row in zip(faults, again, strict=True) if len(again) == len(faults) else ():
        better = line(row, said)
        # A line that still leaves out the "not" is better than none: the page says so.
        if not _fault(better) or (isinstance(better, Line) and isinstance(made[place][1], str)):
            made[place] = (row, better)
    return made


async def written(
    talk: Talk, ask: Ask, seed: int = 0, promised: Sequence[Line] = ()
) -> tuple[list[Line], list[NotAsked], bool]:
    """The lines that can be used, those that can't, and if the model gave a usable reply."""
    said, lines, thrown_out = talk.statements(), list[Line](), list[NotAsked]()
    prompt = w.CHARTER.format(
        said=numbered(said),
        open=opened([one.text for one in talk.left_open()]),
        promised="\n".join(f"- {one.text}" for one in promised) or "(none)",
    )
    try:
        rows = rows_of(await ask(prompt, w.rows("charter", **w.CHARTER_FORM), seed), "lines")
        replied = True
    except NoAnswer:
        rows, replied = [], False
    for row, made in await _once_more(rows, said, ask, seed):
        if isinstance(made, str):
            text = str(row.get("text", "")) if isinstance(row, dict) else ""
            thrown_out.append(NotAsked(text=shown(text)[:300] or "(no text)", why=made))
        elif plain(made.text) not in {plain(one.text) for one in lines}:
            lines.append(made)
    # No answer gets lost: one that no line rests on becomes a line of its own. A promise is no
    # such line, because it says nothing of what was chosen.
    used = {place for one in lines for place in one.places}
    lines += [_by_itself(one) for one in said if one.asked and one.source not in used]
    return lines, thrown_out, replied


def listed(lines: Sequence[Line], stars: Sequence[int] = ()) -> str:
    return "\n".join(
        f"{n}. {'* ' if n - 1 in stars else ''}{one.text}" for n, one in enumerate(lines, 1)
    )
