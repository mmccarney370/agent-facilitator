"""The screen "My idea": what the owner reads of an idea, and what a click of theirs does to it.

It has no rule of its own. What may happen is decided in `planner/desk.py`, for the terminal and
the page alike, and the words come from the same functions. Each thing that the owner can do has a
key, which is the fingerprint of what they read there. If that is something else by now, the key is
gone, and nothing is done. So nobody signs a text that they have not seen.

No real model reads an idea here yet. The examples have replies that were written by hand.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import os
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from threading import Thread
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from facilitator.core import notices
from facilitator.page.waiting import Gone, Text
from facilitator.planner import able, answers, charter, command, desk, examples, screen, steps
from facilitator.planner.answers import Row
from facilitator.planner.desk import Desk, Refused
from facilitator.planner.lines import Line
from facilitator.planner.questions import Batch, Question
from facilitator.planner.talk import LEAVE

LONGEST = 30_000  # Characters of an idea.
OWN = "my-idea.txt"
WHERE = "on the page"
NOBODY_READS = (
    "No model reads your own idea yet, so there is no button to send it. What you type here is "
    "kept on this computer until then. To see how it goes on, open one of the examples below."
)
GROUPS: dict[str, str] = {
    "decide": "Please decide: we never asked you about these",
    "yours": "Your words and your choices",
    "promise": "What these answers promise",
    "ours": "What you left to us, and small things that we chose",
    "always": "What always has to hold, added by us",
}
WORKING: dict[str, str] = {
    "reading your idea": "The model reads your idea.",
    "looking for more questions": "That was the last one so far. The model still looks for more.",
    "going over your answers": "The model goes over all your answers together.",
    "writing the charter": "The model writes the charter.",
    "making the steps": "The model divides it into steps.",
    "writing the tests": "Your examples are written as tests now, and tried.",
}


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Choice(_Part):
    say: str
    label: str
    marks: tuple[str, ...] = ()  # A few words that must not be missed, next to the answer.


class Field(_Part):
    name: Literal["words", "test"]
    label: str


class Act(_Part):
    """One thing that the owner can do. Nothing in it is chosen or filled in beforehand."""

    label: str
    key: str
    choices: tuple[Choice, ...] = ()
    fields: tuple[Field, ...] = ()
    word: str = ""  # They have to type it before the button works.
    before: str = ""


class Fold(_Part):
    """Closed at first. What has to be known never stands only in here."""

    label: str
    button: bool = False  # It weighs as much as the buttons beside it, so it looks like one.
    texts: tuple[Text, ...] = ()
    acts: tuple[Act, ...] = ()


class Card(_Part):
    over: str = ""  # Small, above the heading.
    head: str = ""
    texts: tuple[Text, ...] = ()
    acts: tuple[Act, ...] = ()
    folds: tuple[Fold, ...] = ()
    how: Literal["", "title", "needs you", "done"] = ""
    go: Literal["", "waiting"] = ""  # A button that only leads to another screen.
    step: str = ""  # The key of a built step. It can be tried, and what it changed can be read.


class View(_Part):
    place: str  # Another one means that something else is shown, so the page begins at its top.
    title: str
    cards: tuple[Card, ...]
    told: tuple[str, ...] = ()
    working: str = ""
    own: str | None = None  # The box for the owner's own idea, with what is in it.


Do = Callable[[dict[str, str]], Sequence[str] | None]


def words(*some: str, head: str = "") -> tuple[Text, ...]:
    return tuple(Text(says=one, head="" if n else head) for n, one in enumerate(some) if one)


def rows(some: Iterable[Row]) -> tuple[Text, ...]:
    """What the terminal shows, without its indents. "6." and "You see:" stay in front."""
    return tuple(
        Text(says=f"{one.first.strip(' -')} {one.text}".strip()) for one in some if not one.empty
    )


def as_it_is(text: str) -> tuple[Text, ...]:
    return (Text(says=text.strip("\n"), how="as it is"),)


def in_the_background(kind: notices.Kind) -> None:
    """The desktop may take its time, and nobody should wait for it here."""
    Thread(target=notices.send, args=(kind,), daemon=True).start()


class Ideas:
    """At most one idea is open. `home` is the tool's own folder."""

    def __init__(self, home: Path, played: Path = command.PLAYED) -> None:
        self.home, self.played = home, played
        self.at: Desk | None = None
        self.name = ""
        self.told: list[str] = []
        self.failed = ""
        self._open = contextlib.ExitStack()
        self._aside: asyncio.Task[Batch] | None = None
        self._work: asyncio.Task[list[str]] | None = None
        self._since, self._opening = 0.0, False
        self._acts: dict[str, Do] = {}
        self._view: View | None = None

    # --- What the server asks for. ---

    def view(self) -> dict[str, Any]:
        if self._view is None:
            self._acts = {}
            self._view = self._home() if self.at is None else self._shown(self.at)
        since = int(time.monotonic() - self._since) if self._view.working else 0
        return self._view.model_dump() | {"seconds": since}

    async def do(self, key: str, said: dict[str, str]) -> bool:
        """Only for a click of the owner's. False if nothing was done."""
        self.view()
        if (act := self._acts.get(key)) is None:
            raise Gone
        try:
            told = act(said)
        except Refused as error:
            self._changed([str(error)])
            return False
        self._changed(told or [])
        looked = self._aside
        self._go_on()
        # What comes quickly is there at once, and the owner is not interrupted by it later.
        until, self._opening = time.monotonic() + command.SOON, True
        while (left := until - time.monotonic()) > 0:
            new = self._aside if self._aside is not looked else None
            if not (some := {one for one in (self._work, new) if one}):
                break
            await asyncio.wait(some, timeout=left, return_when=asyncio.FIRST_COMPLETED)
            await asyncio.sleep(0)
        self._opening = False
        return True

    def close(self) -> None:
        """What was answered is kept. What a model was working on is begun again next time."""
        for one in (self._aside, self._work):
            if one:
                one.cancel()
        self._aside = self._work = None
        self.at, self.name, self.failed = None, "", ""
        self._open.close()
        self._changed([])

    def _changed(self, told: Sequence[str]) -> None:
        self.told, self._view = [one.strip() for one in told if one.strip()], None

    # --- What the model does meanwhile. ---

    def _go_on(self) -> None:
        """Begins whatever is the model's turn. While the owner answers the first questions, the
        rest of them is worked out."""
        at = self.at
        if at is None or self._work or self.failed:
            return
        if self._aside is None and (more := at.more()):
            self._aside = asyncio.ensure_future(more)
            self._aside.add_done_callback(self._looked)
        if at.work and at.work != "looking for more questions":
            self._work = asyncio.ensure_future(at.go_on())
            self._work.add_done_callback(self._worked)
        if at.work:
            self._since, self._view = time.monotonic(), None

    def _worked(self, task: asyncio.Task[list[str]]) -> None:
        if task is not self._work:  # The idea was closed meanwhile.
            return
        self._work = None
        self._ended(task, lambda: task.result())

    def _looked(self, task: asyncio.Task[Batch]) -> None:
        if task is not self._aside or self.at is None:
            return
        self._aside, at = None, self.at

        def take() -> list[str]:
            before = len(at.draft.batches[0].questions)
            told = at.take(task.result())
            many = len(at.draft.batches[0].questions) - before
            new = f"{many} more question{'s' * (many != 1)}" if many else "No more questions"
            # Whoever has just opened it hasn't seen it without them.
            return [*([] if self._opening else [f"We have looked at the rest: {new}."]), *told]

        self._ended(task, take)

    def _ended(self, task: asyncio.Task[Any], told: Callable[[], list[str]]) -> None:
        if task.cancelled():
            return
        try:
            self._changed([*self.told, *told()])
        except Exception as error:  # Whatever it is: else the owner would wait for ever.
            self.failed = f"{type(error).__name__}: {error}"
            self._changed(self.told)
            return
        self._go_on()

    # --- The pieces. ---

    def _act(self, label: str, about: object, do: Do, **more: Any) -> Act:
        """`about` is all that the owner reads there and that their click is about."""
        text = json.dumps([self.name, label, about], ensure_ascii=False, default=str)
        key = hashlib.sha256(text.encode()).hexdigest()
        self._acts[key] = do
        return Act(label=label, key=key, **more)

    # --- Without an open idea. ---

    def own(self) -> str:
        try:
            return (self.home / "ideas" / OWN).read_text("utf-8")
        except FileNotFoundError:
            return ""

    def keep_own(self, text: str) -> list[str]:
        """Kept while the owner types. Returns what can't be built yet, line by line."""
        if len(text) > LONGEST:
            raise Refused(f"It is longer than {LONGEST:,} characters, so it wasn't kept.")
        path = self.home / "ideas" / OWN
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            file.write(text)
        part.replace(path)
        self._view = None
        return self.cant(text)

    @staticmethod
    def cant(text: str) -> list[str]:
        found = [(line.strip(), able.sign(line)) for line in text.splitlines()]
        return [
            f'"{line}": it {able.FEW[needs]}, and that can\'t be built yet. You can leave it in.'
            for line, needs in found
            if needs
        ]

    def _home(self) -> View:
        cards = [
            Card(head="What do you want to have built?", texts=words(
                "Write it as you would tell a friend. Small letters, half sentences and one thing "
                "on each line are fine.", able.TODAY, NOBODY_READS)),
        ]  # fmt: skip
        for script in sorted(self.played.glob("*.json")):
            cards.append(self._example(script))
        return View(place="home", title="My idea", cards=tuple(cards), told=tuple(self.told),
                    own=self.own())  # fmt: skip

    def _example(self, script: Path) -> Card:
        path, name = command.place(script, self.home), script.stem.replace("-", " ")
        begun = desk.draft_path(path)
        how, label = "Not begun yet.", "Open it"
        if begun.exists():
            how, label = "You have begun it. It goes on where you stopped.", "Go on with it"
        acts = [self._act(label, str(script), lambda _: self.open(script))]
        if begun.exists():
            acts.append(self._act(
                "Begin it again", str(script), lambda _: self.open(script, again=True),
                before="Your old answers are put aside, and not deleted.",
            ))  # fmt: skip
        return Card(head=f"An example: {name}", texts=words(how), acts=tuple(acts))

    def open(self, script: Path, again: bool = False) -> None:
        path = command.place(script, self.home)
        ask, new = command.begin(script)
        with contextlib.ExitStack() as stack:
            stack.enter_context(desk.only_one(path, WHERE))
            self.at = Desk.opened(path, ask, new, again=again)
            self.at.where, self.at.tell = WHERE, in_the_background
            self.name = path.stem
            self._open = stack.pop_all()

    # --- An open idea. ---

    def _shown(self, at: Desk) -> View:
        name = self.name.replace("-", " ").removeprefix("scripted ")
        idea = Fold(label="The idea, word for word", texts=as_it_is(at.draft.idea))
        example = " ".join(answers.banner(at.draft.model, "the page")).strip()
        cards = [Card(texts=words(example), folds=(idea,))]
        working, place = "", str(at.stage)
        if self.failed:
            cards.append(Card(
                head="It didn't work", how="needs you",
                texts=words("Nothing of yours is lost. This is what went wrong:", self.failed),
                acts=(self._act("Try again", self.failed, self._again),),
            ))  # fmt: skip
        elif at.work:
            working = WORKING[at.work]
        elif at.question:
            place = f"question {at.question.id}"
            cards += self._question(at, at.question)
        else:
            cards += {
                "charter": self._charter, "steps": self._steps, "tests": self._tests,
            }.get(at.stage, self._end)(at)  # fmt: skip
        if trace := desk.signed_so_far(at.path):
            cards.append(Card(
                head="Signed so far",
                texts=words(*trace, "You got a notice for each of them. If one isn't yours, a "
                                    "program under your own account did it: don't sign any more."),
            ))  # fmt: skip
        if (
            at.draft.answers
            and not at.work
            and not self.failed
            and at.stage in ("questions", "charter")
        ):
            cards.append(self._said(at))
        cards.append(Card(acts=(self._act(
            "Close this idea", "", lambda _: self.close(),
            before="Everything that you answered is kept.",
        ),)))  # fmt: skip
        return View(place=f"{name}: {place}", title=name.capitalize(), cards=tuple(cards),
                    told=tuple(self.told), working=working)  # fmt: skip

    def _again(self, _: dict[str, str]) -> None:
        self.failed = ""

    # --- The questions. ---

    def _choices(self, one: Question, shown: screen.Asked) -> tuple[Choice, ...]:
        some = [
            Choice(say=two.letter, label=f"{two.letter}) {two.text}{' ...' * two.more}",
                   marks=two.marks)
            for two in shown.choices
        ]  # fmt: skip
        if one.suggested is not None:
            some.append(Choice(say="any", label="I leave it to you"))
        some.append(Choice(say="later", label="Leave it open for later"))
        return tuple(some)

    @staticmethod
    def _typed(said: dict[str, str]) -> str:
        """The letter of an answer, or their own words. Exactly what the terminal would get."""
        return said.get("say") or said.get("words", "")

    def _asked(self, one: Question, shown: screen.Asked, label: str, do: Do, where: int = 0) -> Act:
        return self._act(
            label, [where, shown.model_dump()], do, choices=self._choices(one, shown),
            fields=(Field(name="words", label="Or in your own words:"),),
        )  # fmt: skip

    def _question(self, at: Desk, one: Question) -> list[Card]:
        said = {two.question: two for two in at.draft.answers}
        batch = next(two for two in at.draft.batches if one in two.questions)
        whole, shown = screen.screen(batch), screen.asked(one, batch.said, said)
        nth, many = batch.questions.index(one) + 1, len(batch.questions)
        acts = [self._asked(one, shown, "Save and go on",
                            lambda said: at.answer(one.id, self._typed(said)))]  # fmt: skip
        if one.detail:
            acts.append(self._act(
                "Leave this and all other details to you", shown.model_dump(),
                lambda _: at.answer(one.id, LEAVE),
                before="They stand in the charter as our suggestions.",
            ))  # fmt: skip
        start = f"Question {one.id[1:]} of {many}{' so far' * bool(batch.more)}"
        if batch.second:
            start = f"Question {one.id[1:]}. The second and last batch, {nth} of {many}"
        # Its first lines name the example, which stands above, and how to type in the terminal.
        about = [text for text in whole.head[1:] if screen.HOW not in text]
        cards = [Card(texts=words(*about))] if nth == 1 and about else []
        cards.append(Card(
            over=start, head=shown.text, how="needs you",
            texts=words(*shown.before, *shown.after), acts=tuple(acts),
            folds=(Fold(label="Show details", texts=as_it_is(shown.details)),),
        ))  # fmt: skip
        more = words(*whole.know, whole.hidden)
        if more:
            cards.append(Card(
                head=screen.NOT_ASKED, texts=more,
                folds=(Fold(label="Show all details", texts=as_it_is(whole.details)),),
            ))  # fmt: skip
        return cards

    def _said(self, at: Desk) -> Card:
        """The owner's answers so far. Each can be given again, as with "change 3"."""
        given, folds = {one.question: one for one in at.draft.answers}, []
        for id, one in at.talk.questions().items():
            if id not in given:
                continue
            what = {"later": "You left it open.", "does not apply": "It had no point."}.get(
                given[id].how, given[id].words
            )
            folds.append(Fold(
                label=f"{id[1:]}. {one.text}", texts=words(f"Your answer: {what}"),
                acts=(self._act(
                    "Answer this again", [id, what], lambda _, id=id: at.change(id),  # type: ignore[misc]
                    before="Whatever was asked because of this answer is asked again as well.",
                ),),
            ))  # fmt: skip
        return Card(head="Your answers so far", folds=tuple(folds))

    # --- The charter. ---

    def _charter(self, at: Desk) -> list[Card]:
        now, left, why = at.charter, at.undecided(), charter.why_not(at.charter)
        top = [
            "The program is built from these lines alone. Each one says where it comes from, and "
            "how you could see that it is met. If a line is not what you mean, change it before "
            "you sign."
        ]
        cards = [Card(
            head=f"Your charter: {len(now.lines)} lines, not signed",
            texts=(
                *words(*top),
                *words(*why, head="You can't sign this yet"),
                *words(charter.cant_build(now), head="The tool can't build all of this yet"),
                *words(*now.open_cases, head="Nothing says what happens here"),
                *(words("If you sign it like this, the program could do anything then. You can add "
                        "a line about it below.") if now.open_cases else ()),
                *words(*charter.overview(now), head="Where you are needed"),
                *words(charter.looked_at(now)),
            ),
        )]  # fmt: skip
        for group in charter.TITLES:
            some = [one for one in now.lines if one.group == group]
            head = GROUPS[group]
            if group == "decide" and some and not left:
                head = "You decided about these"
            cards += [Card(head=head, how="title")] if some else []
            cards += [self._line(at, one) for one in some]
        open_, none = charter.not_in_it(now)
        cards += [
            Card(head="Left open by you", texts=words(*open_)),
            Card(head="What gave no line", texts=words(*none)),
            Card(folds=(Fold(label="Add a line of my own", acts=(self._own(
                "Add this line", now.digest(),
                lambda said: at.add(said.get("words", ""), said.get("test", ""))),)),)),
        ]  # fmt: skip
        if why:
            cards.append(Card(head="You can't sign yet", texts=words(*why)))
        else:
            seen = now.digest()
            act = self._sign(
                "Sign the charter", "sign", f"all {len(now.lines)} lines", [seen, now.kept],
                lambda: at.sign_charter(seen),
            )  # fmt: skip
            cards.append(Card(head="Sign the charter", how="needs you", acts=(act,)))
        return cards

    def _own(self, label: str, about: object, do: Do) -> Act:
        return self._act(label, about, do, fields=(
            Field(name="words", label="Your words for it:"),
            Field(name="test", label="How would you see that it is met? Leave it empty if you "
                                     "can't say."),
        ))  # fmt: skip

    def _sign(
        self, label: str, word: str, what: str, about: object, do: Callable[[], object]
    ) -> Act:
        def signed(said: dict[str, str]) -> list[str]:
            if said.get("word") != word:
                raise Refused(f'Nothing is signed. The word to type is "{word}".')
            do()
            return [f"Signed: {what}."]

        return self._act(
            label, about, signed, word=word,
            before=f'To sign {what}, type "{word}" and then press the button. Enter does nothing.',
        )  # fmt: skip

    def _line(self, at: Desk, one: Line) -> Card:
        now, number = at.charter, one.number
        mark, how, acts, folds = [charter.mark(one, now), number], "", list[Act](), list[Fold]()
        texts, chosen = list(words(*charter.about(one, now))), at.draft.choices
        if one.group == "decide":
            mine = {two.question.id for two in charter.open_to(one, now)}
            picked = [two for two in chosen if two.question.id in mine]
            if picked:
                texts += words(
                    *(f"You chose: {two.said.words}" for two in picked),
                    "The charter is written again with it, once all these lines are decided.",
                    head="Your decision",
                )
            elif one in at.undecided():
                how = "needs you"
                texts += words("Not decided yet.")
            else:
                texts += words("You decided to keep it.")
            if picked or how:
                acts.append(self._act("Keep this", mark, lambda _: at.keep(number)))
        ours = [two for two in now.ours if two.question.id in one.places]
        if ours:
            known = at.said()
            folds.append(Fold(label="Choose something else", button=bool(acts), acts=tuple(
                self._asked(two.question, shown, "Take this instead",
                            lambda said, id=two.question.id: at.choose(  # type: ignore[misc]
                                number, id, self._typed(said)), number)
                for two in ours
                for shown in [screen.asked(two.question, now.said, known)]
            ), texts=words(*(two.question.text for two in ours))))  # fmt: skip
        folds.append(Fold(label="Say it in my own words", acts=(self._own(
            "Take my words", mark,
            lambda said: at.fix(number, said.get("words", ""), said.get("test", "")),
        ),)))  # fmt: skip
        return Card(
            head=f"{number}. {one.text}", texts=tuple(texts), acts=tuple(acts), folds=tuple(folds),
            how="needs you" if how else "",
        )  # fmt: skip

    # --- The steps. ---

    def _back(self, at: Desk) -> Card:
        return Card(acts=(self._act(
            "Go back to the charter", at.charter.digest(), lambda _: at.back(),
            before="After a change you sign it again. Steps that stay the same stay signed.",
        ),))  # fmt: skip

    def _steps(self, at: Desk) -> list[Card]:
        now, made = at.steps, at.charter
        many, left = len(now.steps), steps.unsigned(now, made)
        cards = [Card(
            head=f"The plan: {many} step{'s' * (many != 1)}, {many - len(left)} signed",
            texts=(
                *(words(*now.faults, head="These steps can't be signed, because something is "
                                          "wrong with them") if now.faults else words(
                    "They are built one after the other. You try each one before the next begins. "
                    f"All {len(made.lines)} lines of your charter are in here, each in exactly one "
                    "step. Each step is signed by itself.")),
                *words(*(answers.NO_REPLY.format(one) for one in now.not_looked)),
            ),
        )]  # fmt: skip
        for one in now.steps:
            cards.append(self._step(at, one, many))
        return [*cards, self._back(at)]

    def _step(self, at: Desk, one: steps.Step, many: int) -> Card:
        now, made, n = at.steps, at.charter, one.number
        done, seen = steps.is_signed(one, now, made), steps.digest(one, made)
        wrong = Fold(label="Something is wrong with this step", acts=(self._act(
            "Make new steps", [n, seen], lambda said: at.wrong(n, said.get("words", "")),
            fields=(Field(name="words", label="What should be different about it?"),),
        ),))  # fmt: skip
        acts = tuple(
            self._act(f"Answer question {id[1:]}", [n, seen, id],
                      lambda _, id=id: at.answer_open(int(id[1:])))  # type: ignore[misc]
            for id in one.needs
        )  # fmt: skip
        why = steps.why_not(now, n)
        cant = f"You can't yet: {why}." if why else ""
        if not done and not why:
            acts += (self._sign(f"Sign step {n}", f"sign {n}", f"step {n}", [n, seen],
                                lambda: at.sign_step(n, seen)),)  # fmt: skip
        return Card(
            head=f"Step {n} of {many}: {one.title}", acts=acts, folds=(wrong,),
            texts=(*rows(steps.about(one, now, made)),
                   *words("Signed." if done else f"Not signed. {cant}".strip())),
            how="done" if done else "needs you",
        )  # fmt: skip

    # --- The tests in code. ---

    def _tests(self, at: Desk) -> list[Card]:
        now, seen = at.tests, at.tests.digest()
        left, unsure = examples.undecided(now), examples.doubtful(now)
        many = len([one for one in now.examples if one.code])
        cards = [Card(
            head=f"Your examples as tests: {many}, not signed",
            texts=(*words(examples.WHAT), *rows(examples.needed(now))),
            folds=(Fold(label="Show them as code", texts=as_it_is(examples.as_code(now))),),
        )]  # fmt: skip
        fine = [one for one in now.examples if one.code and not one.doubts]
        none = [one for one in now.examples if not one.code]
        for title, part in (
            ("Doubtful", unsure), ("These did what they should", fine), ("No test in code", none),
        ):  # fmt: skip
            cards += [Card(head=title, how="title")] if part else []
            cards += [self._test(at, one, seen) for one in part]
        if meaning := rows(examples.in_words(now)):
            cards.append(Card(head="What the words in the tests mean", texts=meaning))
        if left:
            some = ", ".join(map(str, left))
            cards.append(Card(head="You can't sign yet", texts=words(
                f"Your decision is still missing for the test of line {some}.")))  # fmt: skip
        else:
            act = self._sign("Sign the tests", "sign", "all tests, with what you decided",
                             seen, lambda: at.sign_tests(seen))  # fmt: skip
            cards.append(Card(head="Sign the tests", how="needs you", acts=(act,)))
        return [*cards, self._back(at)]

    def _test(self, at: Desk, one: examples.Example, seen: str) -> Card:
        acts = tuple(
            self._act(label, [one.line, seen],
                      lambda _, take=take: self._decided(at, one.line, take, seen))  # type: ignore[misc]
            for label, take in (("It means what I meant", True), ("Do without this test", False))
        ) if one.code else ()  # fmt: skip
        open_ = one.line in examples.undecided(at.tests)
        return Card(texts=rows(examples.about(one, at.tests)), acts=acts,
                    how="needs you" if open_ else "")  # fmt: skip

    @staticmethod
    def _decided(at: Desk, line: int, take: bool, seen: str) -> list[str]:
        at.decide_test(line, take, seen)
        return [f"The test of line {line} {'is right' if take else 'is left out'}."]

    # --- When nothing more is to be done here. ---

    def _end(self, at: Desk) -> list[Card]:
        path = at.path
        files = [f"Your signed charter: {path.with_suffix('.txt')}"]
        if at.stage == "can't be built":
            return [Card(head="You signed the charter, and there are no steps", texts=words(
                "The tool can't build all of it yet.", charter.cant_build(at.charter), *files)),
                self._back(at)]  # fmt: skip
        files += [
            f"Your signed {what}: {of(path).with_suffix('.txt')}"
            for what, of in (("steps", desk.steps_path), ("tests", desk.tests_path))
        ]
        return [
            Card(
                head="All of it is signed", how="done",
                texts=(
                    *words(*files, "It is an example. No model read this idea, and its replies "
                                   "were written by hand."),
                    Text(head="To build it, make a new, empty folder, and in the terminal",
                         says=f"facilitator setup FOLDER\nfacilitator start FOLDER --idea "
                              f"{path.stem}", how="command"),
                ),
            ),
            self._back(at),
        ]  # fmt: skip
