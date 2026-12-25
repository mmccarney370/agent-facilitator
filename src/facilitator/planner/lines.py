"""The lines of the charter, as a model writes them and as code checks them.

They are written for the first time before the second batch, to see where two of them leave a case
open, and again when all answers are known.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Literal

from facilitator.planner import wording as w
from facilitator.planner.idea import Part, Quote, Statement, plain, quoted, shown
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

    @property
    def places(self) -> set[str]:
        return {quote.source for quote in self.sources}


def line(row: object, said: Sequence[Statement]) -> Line | str:
    """A line that can be shown to the owner, or what is wrong with it."""
    if not isinstance(row, dict) or not isinstance(row.get("from"), list):
        return "it is not in the form that was asked for"
    text, example = shown(str(row.get("text", ""))), shown(str(row.get("example", "")))
    if not plain(text):
        return "it says nothing"
    if len(text.split()) > 45 or len(example.split()) > 65:
        return "it is too long to be read easily"
    sources = [quoted(one, said) for one in row["from"]]
    if not sources:
        return "it does not say where it comes from"
    real = tuple(one for one in sources if one)
    if len(real) < len(sources):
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
    for row in rows:
        made = line(row, said)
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
