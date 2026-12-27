"""`facilitator idea`: from an idea in plain words to a charter and steps that the owner signs.

This only shows and asks. What may happen is decided in `desk.py`, for the terminal and the page
alike. For now a file with scripted replies stands in for the model. No real model is asked, and
nothing is sent anywhere.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections.abc import Callable, Coroutine, Sequence
from concurrent.futures import Future
from contextlib import suppress
from pathlib import Path
from threading import Thread
from typing import Any

from facilitator.planner import answers, charter, desk, examples, screen, steps
from facilitator.planner.desk import Desk, Draft, Refused
from facilitator.planner.idea import plain, shown
from facilitator.planner.questions import SCRIPTED, Batch, Question
from facilitator.planner.scripted import Scripted
from facilitator.planner.talk import ALL
from facilitator.verify.reviewer import Ask

# Until a real model reads ideas, the examples are in our repository, and not in an installed tool.
PLAYED = Path(__file__).parents[3] / "experiments" / "2026-12-25-planner"
# If the rest of the questions is there within this many seconds, it is shown at once.
SOON = 0.5
SIGN = "sign"
PROMPT = "Type one of these. Enter does nothing: "
CHARTER = f"""What now?
  {SIGN}        sign this charter, once every line is decided
  keep 1      take line 1 as it stands, if it needs your decision
  decide 2    choose for line 2, if it rests on a suggestion that we never asked you about
  change 3    answer question 3 again, and see the charter that follows
  fix 5       write line 5 in your own words
  add         write one more line
  stop        leave without signing. What you answered is kept"""
STEP_CHOICES = f"""What now?
  {SIGN} 1      sign step 1. Each step is signed by itself
  wrong 2     say what should be different about step 2, and see new steps
  answer 6    answer question 6, which you left open
  back        go back to the charter. After a change you sign it again
  stop        leave. The charter stays signed, and you can go on from here later"""


TEST_CHOICES = f"""What now?
  {SIGN}        sign the tests, once every doubtful one is decided
  right 7     the test of line 7 means what you meant
  leave 7     do without the test of line 7. Your words stay as they are
  back        go back to the charter, to change your words. Then you sign it again
  stop        leave. What you signed stays signed, and you can go on from here later"""


def load(path: Path) -> tuple[str, Ask]:
    script = json.loads(path.read_text())
    if not isinstance(script, dict) or not {"idea", "replies"} <= script.keys():
        raise ValueError(f"{path} is no script: it needs an idea and replies")
    return str(script["idea"]), Scripted(script["replies"])


def place(script: Path, folder: Path) -> Path:
    """Where the signed charter of an example goes. The same for the terminal and the page."""
    return folder / "ideas" / f"{SCRIPTED}-{script.stem}.json"


def can_play(draft: Path, source: str, played: Path) -> bool:
    """Is this an idea of an example that the page can go on with?"""
    name = draft.name.removesuffix("-draft.json").removeprefix(f"{SCRIPTED}-")
    script = played / f"{name}.json"
    return script.exists() and hashlib.sha256(script.read_bytes()).hexdigest() == source


def begin(script: Path) -> tuple[Ask, Draft]:
    idea, ask = load(script)
    source = hashlib.sha256(script.read_bytes()).hexdigest()
    return ask, Draft(idea=idea, model=SCRIPTED, source=source)


def run(script: Path, folder: Path, ask_owner: Callable[[str], str], again: bool = False) -> int:
    """`ask_owner` has to reach a person at a terminal."""
    path, (ask, new) = place(script, folder), begin(script)
    try:
        with desk.only_one(path, "in a terminal"):
            at = Desk.opened(path, ask, new, again=again)
            try:
                Terminal(at, ask_owner).all()
            except (KeyboardInterrupt, EOFError):
                print()
    except Refused as error:
        print(error)
        return 1
    if not at.draft.signed:
        print("Not signed. Your answers are kept. The same command goes on from here.")
        return 0
    print(f"Your signed charter: {path.with_suffix('.txt')}")
    if at.draft.now is None or not at.draft.now.signature:
        print("It is from before your last change. The new one isn't signed.")
    if at.stage in ("tests", "done"):
        print(f"Your signed steps: {desk.steps_path(path).with_suffix('.txt')}")
    if at.stage == "tests":
        print("The tests in code are not signed yet. Nothing is built before that.")
    if at.stage == "done":
        if at.draft.tests:
            print(f"Your signed tests: {desk.tests_path(path).with_suffix('.txt')}")
        print(
            "To build it: make a new, empty folder, choose the agent for it with facilitator "
            f"setup FOLDER, and type: facilitator start FOLDER --idea {path.stem}"
        )
    print("It is an example. No model read this idea, and its replies were written by hand.")
    return 0


class Aside:
    """What the model works out while the owner types. It runs in a thread of its own, touches
    nothing of the draft, and ends with the program."""

    def __init__(self, work: Coroutine[Any, Any, Batch]) -> None:
        self.found: Future[Batch] = Future()
        Thread(target=self._run, args=(work,), daemon=True).start()
        with suppress(TimeoutError):
            self.found.exception(SOON)

    def _run(self, work: Coroutine[Any, Any, Batch]) -> None:
        try:
            self.found.set_result(asyncio.run(work))
        except BaseException as error:  # Whatever it is: else the owner would wait for ever.
            self.found.set_exception(error)


class Terminal:
    """Shows an idea in a terminal, and hands on what the owner types."""

    def __init__(self, at: Desk, ask_owner: Callable[[str], str]) -> None:
        self.at, self.ask_owner = at, ask_owner
        self.aside: Aside | None = None

    def all(self) -> None:
        at = self.at
        if at.resumed:
            print(
                "You began this idea before, and it goes on where you stopped. To begin again, "
                "add --again to the command. What you have now is then put aside.\n"
            )
            if at.question:
                self.batch()
        while at.stage != "done":
            if self.aside is None and (more := at.more()):
                self.aside = Aside(more)
            waits = at.work == "looking for more questions"
            if self.aside and (waits or self.aside.found.done()):
                self.the_rest(self.aside)
                self.aside = None
            elif what := at.work:
                if what == "writing the tests":
                    print("Your examples are written as tests now, and tried. This takes a while.")
                tell = asyncio.run(at.go_on())
                if what in ("reading your idea", "going over your answers"):
                    self.batch()
                self.tell(tell)
            elif at.question:
                self.question(at.question)
            elif at.stage == "charter":
                if not self.charter():
                    return
            elif at.stage == "steps":
                if not self.steps():
                    return
            elif at.stage == "tests":
                if not self.tests():
                    return
            else:
                print("\nYou signed it. The tool can't build all of it yet, so there are no steps.")
                return

    def the_rest(self, aside: Aside) -> None:
        """The questions that were found while the owner answered the first ones."""
        if not aside.found.done():
            print("That was the last one so far. We are still looking for more. One moment.\n")
        whole, seen = aside.found.result(), len(self.at.draft.batches[0].questions)
        tell = self.at.take(whole)
        self.around(screen.screen(whole, seen))
        self.tell(tell)

    def tell(self, lines: Sequence[str]) -> None:
        for line in lines:
            print(line)

    def batch(self) -> None:
        """What there is to know of the last batch, before the first of its questions. Each question
        is shown when its turn comes, so that nobody has to read it twice."""
        batches = self.at.draft.batches
        if len(batches) == 1 or batches[-1].questions:
            self.around(screen.screen(batches[-1]))
        else:
            print("We went over all your answers together. Nothing calls for a second batch.\n")

    def around(self, shown: screen.Screen) -> None:
        above, below = screen.around(shown)
        if shown.small:
            above += [*answers.lines_of(screen.small(shown.small)), ""]
        if below:
            below += [*answers.lines_of(f'"{ALL}" shows all of it, at any question.'), ""]
        print("=" * answers.WIDTH + "\n" + "\n".join([*above, *below]) + "=" * answers.WIDTH + "\n")

    def question(self, one: Question) -> None:
        at = self.at
        said = {two.question: two for two in at.draft.answers}
        batch = next(two for two in at.draft.batches if one in two.questions)
        print("\n".join(screen.question_text(screen.asked(one, batch.said, said))))
        heard = one.id in said
        while not heard:
            typed = self.ask_owner(answers.your_answer(one))
            if more := screen.opened(typed, one, batch, said):
                print(more)
                continue
            self.tell(at.answer(one.id, typed))
            heard = one.id in {two.question for two in at.draft.answers}

    def typed(self) -> str:
        return " ".join(self.ask_owner(PROMPT).split()).lower()

    def charter(self) -> bool:
        """Until something follows from what the owner typed. False if they leave."""
        at, now = self.at, self.at.charter
        print("=" * answers.WIDTH + "\n" + charter.page(now))
        if at.draft.choices:
            print(self.left())
        print(CHARTER)
        while not at.work and not at.question and at.stage == "charter":
            typed = self.typed()
            what = re.fullmatch(r"(change|fix|decide|keep) (\d+)", typed)
            try:
                if typed == "stop":
                    return False
                if typed == SIGN:
                    at.sign_charter(at.charter.digest())
                elif what and what[1] == "change":
                    self.tell(at.change(f"Q{what[2]}"))
                elif what and what[1] == "decide":
                    self.decide(int(what[2]))
                elif what and what[1] == "keep":
                    at.keep(int(what[2]))
                    if not at.work:
                        print(f"Line {what[2]} stays as it is. {self.left()}")
                elif what:
                    self.fix(int(what[2]))
                elif typed == "add":
                    at.add(*self.own_words())
                elif typed:
                    print(f'"{typed}" is none of them.')
            except Refused as error:
                print(error)
        return True

    def left(self) -> str:
        """What still needs the owner, and what happens then."""
        left, chosen = self.at.undecided(), self.at.draft.choices
        if not left:
            return "Every line is decided now."
        then = " Then the charter is written again with what you chose." if chosen else ""
        return f"Your decision is still missing for {charter.which(left)}.{then}"

    def decide(self, number: int) -> None:
        """The owner chooses something that so far was only our suggestion."""
        at, before = self.at, self.at.draft.choices
        for one in at.suggestions(number):
            # The heading has a number of its own, which would look like a question that was asked.
            lines = answers.shown_question(one.question, at.charter.said, at.said())[2:]
            print("\n".join(lines))
            while True:
                try:
                    self.tell(at.choose(number, one.question.id, self.ask_owner("Your answer: ")))
                    break
                except Refused as error:
                    print(error)
        if at.draft.choices != before and not at.work:
            print(f"Noted. {self.left()}")

    def fix(self, number: int) -> None:
        line = next((one for one in self.at.charter.lines if one.number == number), None)
        if line is None:
            raise Refused(f"There is no line {number}.")
        print(f"Line {number} says now: {line.text}")
        self.at.fix(number, *self.own_words())

    def own_words(self) -> tuple[str, str]:
        words = self.ask_owner("Your words for it: ")
        if not plain(shown(words)):
            raise Refused("Enter changes nothing.")
        test = self.ask_owner("How would you see that it is met? Enter if you can't say: ")
        return words, test

    def steps(self) -> bool:
        """Until something follows from what the owner typed. False if they leave."""
        at, now, made = self.at, self.at.steps, self.at.charter
        print("=" * answers.WIDTH + "\n" + steps.page(now, made))
        print(STEP_CHOICES)
        while not at.work and not at.question and at.stage == "steps":
            typed = self.typed()
            what = re.fullmatch(rf"({SIGN}|wrong|answer) (\d+)", typed)
            number = int(what[2]) if what else 0
            try:
                if typed == "stop":
                    return False
                if typed == "back":
                    at.back()
                elif what and what[1] == SIGN:
                    here = 1 <= number <= len(at.steps.steps)
                    seen = steps.digest(at.steps.steps[number - 1], made) if here else ""
                    left = ", ".join(map(str, at.sign_step(number, seen))) or "none"
                    print(f"Signed: step {number}. Not signed yet: {left}.")
                elif what and what[1] == "wrong":
                    if not 1 <= number <= len(at.steps.steps):
                        raise Refused(f"There is no step {number}.")
                    words = self.ask_owner(f"What should be different about step {number}? ")
                    at.wrong(number, words)
                elif what:
                    self.tell(at.answer_open(number))
                elif typed:
                    print(f'"{typed}" is none of them.')
            except Refused as error:
                print(error)
        return True

    def tests(self) -> bool:
        """Until they are signed, or something else follows. False if the owner leaves."""
        at = self.at
        print("=" * answers.WIDTH + "\n" + examples.page(at.tests, at.steps))
        print(TEST_CHOICES)
        while not at.work and not at.question and at.stage == "tests":
            typed, seen = self.typed(), at.tests.digest()
            what = re.fullmatch(r"(right|leave) (\d+)", typed)
            try:
                if typed == "stop":
                    return False
                if typed == "back":
                    at.back()
                elif typed == SIGN:
                    at.sign_tests(seen)
                elif what:
                    left = at.decide_test(int(what[2]), what[1] == "right", seen)
                    done = "is right" if what[1] == "right" else "is left out"
                    more = ", ".join(map(str, left)) or "none"
                    print(f"The test of line {what[2]} {done}. Not decided yet: {more}.")
                elif typed:
                    print(f'"{typed}" is none of them.')
            except Refused as error:
                print(error)
        return True
