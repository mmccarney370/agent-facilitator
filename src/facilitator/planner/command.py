"""`facilitator idea`: from an idea in plain words to a charter that the owner signs.

For now a file with scripted replies stands in for the model. No real model is asked, and nothing
is sent anywhere.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from pathlib import Path

from facilitator.planner import answers, charter
from facilitator.planner.idea import plain, shown
from facilitator.planner.questions import SCRIPTED, ask_about
from facilitator.planner.scripted import Scripted
from facilitator.planner.second import go_over
from facilitator.planner.talk import Talk
from facilitator.verify.reviewer import Ask

SIGN = "sign"
CHOICES = f"""What now?
  {SIGN}        sign this charter
  change 3    answer question 3 again, and see the charter that follows
  fix 5       write line 5 in your own words
  stop        leave without signing"""


def load(path: Path) -> tuple[str, Ask]:
    script = json.loads(path.read_text())
    if not isinstance(script, dict) or not {"idea", "replies"} <= script.keys():
        raise ValueError(f"{path} is no script: it needs an idea and replies")
    return str(script["idea"]), Scripted(script["replies"])


def run(script: Path, folder: Path, ask_owner: Callable[[str], str]) -> int:
    """`ask_owner` has to reach a person at a terminal."""
    idea, ask = load(script)
    try:
        signed = asyncio.run(_talk(idea, ask, ask_owner))
    except (KeyboardInterrupt, EOFError):
        print()
        signed = None
    if signed is None:
        print("Not signed. Nothing was saved.")
        return 0
    path = folder / "ideas" / f"{SCRIPTED}-{script.stem}.json"
    charter.save(path, signed)
    print(f"Signed. To read it again: {path.with_suffix('.txt')}")
    print("It is an example with scripted replies, so nothing is built from it.")
    return 0


async def _talk(idea: str, ask: Ask, ask_owner: Callable[[str], str]) -> charter.Charter | None:
    first = await ask_about(idea, ask, SCRIPTED)
    print(answers.page(first))
    print("=" * answers.WIDTH + "\nNow your answers, one question at a time.\n")
    talk = Talk(batches=(first,), answers=answers.answer(first, ask_owner))
    second = await go_over(talk, ask)
    print("=" * answers.WIDTH)
    if second.questions:
        print(answers.page(second))
        said = answers.answer(second, ask_owner, talk.answers)
        talk = Talk(batches=(first, second), answers=said)
    else:
        print("We went over all your answers together. Nothing calls for a second batch.\n")
        talk = Talk(batches=(first, second), answers=talk.answers)
    own: dict[str, str] = {}
    draft = await charter.draft(talk, ask)
    while True:
        now = charter.reworded(draft, own)
        print("=" * answers.WIDTH + "\n" + charter.page(now))
        print(CHOICES)
        again = False
        while not again:
            typed = ask_owner("Type one of these. Enter does nothing: ").strip().lower()
            what = re.fullmatch(r"(change|fix)\s+(\d+)", typed)
            if typed == "stop":
                return None
            if typed == SIGN:
                try:
                    return charter.sign(now)
                except ValueError as error:
                    print(error)
            elif what and what[1] == "change":
                changed = _change(talk, f"Q{what[2]}", ask_owner)
                if again := changed is not None:
                    talk = changed or talk
                    draft = await charter.draft(talk, ask)
            elif what:
                again = _fix(now, int(what[2]), own, ask_owner)
            elif typed:
                print(f'"{typed}" is none of them.')


def _change(talk: Talk, id: str, ask_owner: Callable[[str], str]) -> Talk | None:
    if id not in talk.questions():
        print(f"There is no question {id[1:]}.")
        return None
    talk = talk.without(id)
    said = talk.answers
    for batch in talk.batches:
        said = answers.answer(batch, ask_owner, said)
    return Talk(batches=talk.batches, answers=said)


def _fix(
    draft: charter.Charter, number: int, own: dict[str, str], ask_owner: Callable[[str], str]
) -> bool:
    line = next((one for one in draft.lines if one.number == number), None)
    if line is None:
        print(f"There is no line {number}.")
        return False
    print(f"Line {number} says now: {line.text}")
    words = shown(ask_owner("Your words for it: "))
    if not plain(words):
        print("Enter changes nothing.")
        return False
    first = next((old for old, new in own.items() if new == line.text), line.text)
    own[first] = words
    return True
