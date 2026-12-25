"""`facilitator idea`: from an idea in plain words to a charter and steps that the owner signs.

For now a file with scripted replies stands in for the model. No real model is asked, and nothing
is sent anywhere.
"""

from __future__ import annotations

import asyncio
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from facilitator.planner import answers, charter, steps
from facilitator.planner.charter import Charter, Own
from facilitator.planner.gaps import Seen
from facilitator.planner.idea import plain, shown
from facilitator.planner.questions import SCRIPTED, ask_about
from facilitator.planner.scripted import Scripted
from facilitator.planner.second import go_over
from facilitator.planner.steps import Steps
from facilitator.planner.talk import Said, Talk, understood
from facilitator.verify.reviewer import Ask

SIGN = "sign"
PROMPT = "Type one of these. Enter does nothing: "
CHARTER = f"""What now?
  {SIGN}        sign this charter
  decide 2    choose for line 2, if it rests on a suggestion that we never asked you about
  change 3    answer question 3 again, and see the charter that follows
  fix 5       write line 5 in your own words
  add         write one more line
  stop        leave without signing"""
STEP_CHOICES = f"""What now?
  {SIGN} 1      sign step 1. Each step is signed by itself
  wrong 2     say what should be different about step 2, and see new steps
  answer 6    answer question 6, which you left open
  back        go back to the charter. After a change you sign it again
  stop        leave. The charter stays signed, and no steps are saved"""


def load(path: Path) -> tuple[str, Ask]:
    script = json.loads(path.read_text())
    if not isinstance(script, dict) or not {"idea", "replies"} <= script.keys():
        raise ValueError(f"{path} is no script: it needs an idea and replies")
    return str(script["idea"]), Scripted(script["replies"])


def run(script: Path, folder: Path, ask_owner: Callable[[str], str]) -> int:
    """`ask_owner` has to reach a person at a terminal."""
    idea, ask = load(script)
    path = folder / "ideas" / f"{SCRIPTED}-{script.stem}.json"
    talking = Talking(ask, ask_owner, path)
    try:
        asyncio.run(talking.all(idea))
    except (KeyboardInterrupt, EOFError):
        print()
    if not talking.signed:
        print("Not signed. Nothing was saved.")
        return 0
    print(f"Your signed charter: {path.with_suffix('.txt')}")
    if talking.planned:
        print(f"Your signed steps: {talking.steps_path.with_suffix('.txt')}")
    print("It is an example with scripted replies, so nothing is built from it.")
    return 0


@dataclass
class Talking:
    """One idea on its way, from the questions to the last step."""

    ask: Ask
    ask_owner: Callable[[str], str]
    path: Path
    own: dict[str, Own] = field(default_factory=dict)
    seen: Seen = field(default_factory=dict)
    signed: bool = False
    planned: bool = False

    @property
    def steps_path(self) -> Path:
        return self.path.with_name(f"{self.path.stem}-steps.json")

    async def all(self, idea: str) -> None:
        talk = await self.questions(idea)
        earlier = tuple[str, ...]()
        while True:
            done = await self.charter(talk)
            if done is None:
                return
            made, talk = done
            charter.save(self.path, made)
            self.signed = True
            # Steps for an older charter no longer count.
            for old in (self.steps_path, self.steps_path.with_suffix(".txt")):
                old.unlink(missing_ok=True)
            if any(one.beyond for one in made.lines):
                print("\nYou signed it. The tool can't build all of it yet, so there are no steps.")
                return
            again, earlier = await self.steps(made, talk, earlier)
            if again is None:
                return
            talk = again

    async def questions(self, idea: str) -> Talk:
        first = await ask_about(idea, self.ask, SCRIPTED)
        print(answers.page(first))
        print("=" * answers.WIDTH + "\nNow your answers, one question at a time.\n")
        talk = Talk(batches=(first,), answers=answers.answer(first, self.ask_owner))
        second = await go_over(talk, self.ask, seen=self.seen)
        print("=" * answers.WIDTH)
        if second.questions:
            print(answers.page(second))
            said = answers.answer(second, self.ask_owner, talk.answers)
            return Talk(batches=(first, second), answers=said)
        print("We went over all your answers together. Nothing calls for a second batch.\n")
        return Talk(batches=(first, second), answers=talk.answers)

    def typed(self) -> str:
        return " ".join(self.ask_owner(PROMPT).split()).lower()

    async def charter(self, talk: Talk) -> tuple[Charter, Talk] | None:
        """Until the owner signs, or leaves."""
        draft = await charter.draft(talk, self.ask, seen=self.seen)
        while True:
            now = await charter.reworded(draft, self.own, self.ask, seen=self.seen)
            print("=" * answers.WIDTH + "\n" + charter.page(now))
            print(CHARTER)
            again = False
            while not again:
                typed = self.typed()
                what = re.fullmatch(r"(change|fix|decide) (\d+)", typed)
                if typed == "stop":
                    return None
                if typed == SIGN:
                    try:
                        return charter.sign(now), talk
                    except ValueError as error:
                        print(error)
                elif what and what[1] == "change":
                    changed = self.change(talk, f"Q{what[2]}")
                    if again := changed is not None:
                        talk = changed or talk
                        draft = await charter.draft(talk, self.ask, seen=self.seen)
                elif what and what[1] == "decide":
                    changed = self.decide(talk, now, int(what[2]))
                    if again := changed is not None:
                        talk = changed or talk
                        draft = await charter.draft(talk, self.ask, seen=self.seen)
                elif what:
                    again = self.fix(now, int(what[2]))
                elif typed == "add":
                    again = self.write("")
                elif typed:
                    print(f'"{typed}" is none of them.')

    def change(self, talk: Talk, id: str) -> Talk | None:
        if id not in talk.questions():
            print(f"There is no question {id[1:]}.")
            return None
        talk = talk.without(id)
        said = talk.answers
        for batch in talk.batches:
            said = answers.answer(batch, self.ask_owner, said)
        return Talk(batches=talk.batches, answers=said)

    def decide(self, talk: Talk, draft: Charter, number: int) -> Talk | None:
        """The owner chooses something that so far was only our suggestion."""
        line = next((one for one in draft.lines if one.number == number), None)
        ours = [one for one in draft.ours if line and one.question.id in line.places]
        if not ours:
            print(f"Line {number} rests on no such suggestion. Try fix, or change and a question.")
            return None
        found, said = None, talk.all_said()
        for one in ours:
            # The heading has a number of its own, which would look like a question that was asked.
            print("\n".join(answers.shown_question(one.question, draft.said, said)[2:]))
            heard: Said | str = ""
            while isinstance(heard, str):
                heard = understood(one.question, self.ask_owner("Your answer: "), said)
                if isinstance(heard, str):
                    print(heard)
            if heard.how == "later":
                print("Then it stays as we suggested.")
                continue
            if care := answers.take_care(heard):
                print(care)
            found = (found or talk).decided_later(one.question, heard)
        return found

    def fix(self, draft: Charter, number: int) -> bool:
        line = next((one for one in draft.lines if one.number == number), None)
        if line is None:
            print(f"There is no line {number}.")
            return False
        print(f"Line {number} says now: {line.text}")
        first = next((old for old, new in self.own.items() if new.text == line.text), line.text)
        return self.write(first)

    def write(self, old: str) -> bool:
        words = shown(self.ask_owner("Your words for it: "))
        if not plain(words):
            print("Enter changes nothing.")
            return False
        test = shown(self.ask_owner("How would you see that it is met? Enter if you can't say: "))
        self.own[old or words] = Own(words, test if plain(test) else "")
        return True

    async def steps(
        self, made: Charter, talk: Talk, earlier: tuple[str, ...]
    ) -> tuple[Talk | None, tuple[str, ...]]:
        """Until every step is signed, or the owner leaves or goes back to the charter.

        `earlier` is what they signed before going back. A step that is the same to the letter
        stays signed. Any other one is new.
        """
        remarks = list[str]()
        now = (await steps.cut(made, self.ask)).model_copy(update={"signed": earlier})
        while True:
            print("=" * answers.WIDTH + "\n" + steps.page(now, made))
            print(STEP_CHOICES)
            again = False
            while not again:
                typed = self.typed()
                what = re.fullmatch(rf"({SIGN}|wrong|answer) (\d+)", typed)
                if typed == "stop":
                    return None, now.signed
                if typed == "back":
                    return talk, now.signed
                if what and what[1] == SIGN:
                    try:
                        now = steps.sign(now, int(what[2]), made)
                    except ValueError as error:
                        print(error)
                        continue
                    left = steps.unsigned(now, made)
                    print(f"Signed: step {what[2]}. Not signed yet: {_list(left) or 'none'}.")
                    if not left:
                        steps.save(self.steps_path, now, made)
                        self.planned = True
                        return None, now.signed
                elif what and what[1] == "wrong":
                    if 1 <= int(what[2]) <= len(now.steps):
                        again = await self.wrong(now, int(what[2]), remarks)
                    else:
                        print(f"There is no step {what[2]}.")
                    if again:
                        new = await steps.cut(made, self.ask, remarks=remarks)
                        now = new.model_copy(update={"signed": now.signed})
                elif what and f"Q{what[2]}" not in dict(made.left_open):
                    print(f"Question {what[2]} is not open.")
                elif what:
                    changed = self.change(talk, f"Q{what[2]}")
                    return changed or talk, now.signed
                elif typed:
                    print(f'"{typed}" is none of them.')

    async def wrong(self, now: Steps, number: int, remarks: list[str]) -> bool:
        words = shown(self.ask_owner(f"What should be different about step {number}? "))
        if not plain(words):
            print("Enter changes nothing.")
            return False
        remarks.append(f'about "{now.steps[number - 1].title}": {words}')
        return True


def _list(numbers: list[int]) -> str:
    return ", ".join(map(str, numbers))
