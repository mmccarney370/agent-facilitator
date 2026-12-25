"""Looks at all of the owner's answers together, before the charter.

A second batch is asked only if there is a reason: the idea was very vague, two answers don't fit
together, or an answer opens up something important. Otherwise there is none. There is never a
third, and both batches together have at most ten questions.

A clash that there is no room to ask about is not lost: the charter names it, and can't be signed
before it is settled.
"""

from __future__ import annotations

from facilitator.planner.questions import MOST, Batch, Kind, Looking, Question
from facilitator.planner.talk import Talk
from facilitator.verify.reviewer import Ask


def _looking(talk: Talk, ask: Ask, seed: int) -> Looking:
    left_open = tuple(one.text for one in talk.left_open())
    return Looking(ask, talk.statements(), seed, left_open=left_open, decided=talk.decided())


async def go_over(talk: Talk, ask: Ask, seed: int = 0) -> Batch:
    """The second batch. It has no questions if nothing calls for any."""
    (first,) = talk.batches
    looking = _looking(talk, ask, seed)
    looking.carry_over(first.waiting)
    kinds: tuple[Kind, ...] = ("clash", "opened")
    if first.too_early:
        kinds = (*kinds, "vague", "missing", "habit")
    for kind in kinds:
        await looking.look(kind)
    asked = len(first.questions)
    return await looking.batch(first.model, MOST - asked, asked + 1, second=True)


async def clashes_left(talk: Talk, ask: Ask, seed: int = 0) -> tuple[Question, ...] | None:
    """What still doesn't fit after all answers. None if the model gave no usable reply."""
    looking = _looking(talk, ask, seed)
    await looking.look("clash")
    return None if looking.not_looked else tuple(one.question for one in looking.found)
