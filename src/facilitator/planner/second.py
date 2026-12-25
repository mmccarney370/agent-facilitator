"""Looks at all of the owner's answers together, before the charter.

A second batch is asked only if there is a reason: the idea was very vague, two answers don't fit
together, an answer opens up something important, or two lines of the charter to come leave a case
open. Otherwise there is none. There is never a third, and both batches together have at most ten
questions.

What there is no room to ask about is not lost. A clash has to be settled before the charter can be
signed. For an open case the charter has our suggestion, marked as such.
"""

from __future__ import annotations

from facilitator.planner import gaps
from facilitator.planner.idea import plain
from facilitator.planner.lines import written
from facilitator.planner.questions import MOST, Batch, Kind, Looking, Question
from facilitator.planner.talk import Talk
from facilitator.verify.reviewer import Ask


def _looking(talk: Talk, ask: Ask, seed: int) -> Looking:
    left_open = tuple(one.text for one in talk.left_open())
    return Looking(ask, talk.statements(), seed, left_open=left_open, decided=talk.decided())


async def go_over(talk: Talk, ask: Ask, seed: int = 0, seen: gaps.Seen | None = None) -> Batch:
    """The second batch. It has no questions if nothing calls for any."""
    (first,) = talk.batches
    looking = _looking(talk, ask, seed)
    looking.carry_over(first.waiting)
    for kind in ("clash", "opened"):
        await looking.look(kind)
    lines, _, replied = await written(talk, ask, seed)
    if replied:
        cases, lost = await gaps.cases(lines, ask, seed, seen)
        looking.not_looked += lost
        await looking.ask_cases(cases)
    else:
        looking.not_looked.append("cases that two lines of the charter leave open")
    details: tuple[Kind, ...] = ("vague", "missing", "habit")
    for kind in details if first.too_early else ():
        await looking.look(kind)
    asked = len(first.questions)
    return await looking.batch(first.model, MOST - asked, asked + 1, "T", second=True)


async def suggested(talk: Talk, cases: list[str], ask: Ask, seed: int = 0) -> Talk:
    """With a suggestion for each case that is still open after both batches."""
    looking = _looking(talk, ask, seed)
    await looking.ask_cases(cases)
    more = await looking.batch(talk.batches[0].model, 0, letter="U", second=True)
    last = talk.batches[-1]
    known = {
        plain(one.text) for batch in talk.batches for one in (*batch.questions, *batch.later)
    }  # What the owner answered is not decided again.
    new = [one for one in more.later if plain(one.text) not in known]
    both = last.model_copy(update={"later": (*last.later, *new)})
    return talk.model_copy(update={"batches": (*talk.batches[:-1], both)})


async def clashes_left(talk: Talk, ask: Ask, seed: int = 0) -> tuple[Question, ...] | None:
    """What still doesn't fit after all answers. None if the model gave no usable reply."""
    looking = _looking(talk, ask, seed)
    await looking.look("clash")
    return None if looking.not_looked else tuple(one.question for one in looking.found)
