"""One idea on its way, from the first words to the last signed step, and all that may happen to it.

The commands in the terminal and later the page both work on a `Desk`. It decides, and they only
show and ask. So neither has a rule of its own:

- **Every answer is kept at once.** Whoever stops goes on from there, also after a crash. What the
  model was working on is then begun again.
- **One at a time.** A second program that opens the same idea is refused, with the reason.
- **What is signed is what was shown.** A signature names the fingerprint of the text that the
  owner read. If the text is another one by now, nothing is signed.
- **Nothing is signed with a line undecided.** The owner keeps what we suggested or chooses
  something else, one line at a time. What they chose is written into the charter once all are
  decided, so that they wait for the model only once.

Only the owner may cause `sign_charter`, `sign_step`, `decide_test` and `sign_tests` to run. That is
up to whoever shows it.
"""

from __future__ import annotations

import fcntl
import os
from collections.abc import Callable, Coroutine, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from facilitator.core import notices
from facilitator.planner import answers, charter, examples, steps
from facilitator.planner.charter import Charter, Ours, Own
from facilitator.planner.examples import Examples
from facilitator.planner.gaps import Seen
from facilitator.planner.idea import Part, plain, shown
from facilitator.planner.lines import Line
from facilitator.planner.questions import Batch, Question, ask_first, ask_more
from facilitator.planner.second import go_over
from facilitator.planner.steps import Steps
from facilitator.planner.talk import Said, Talk, understood
from facilitator.planner.tryout import Run
from facilitator.verify.evidence import run_requirement_checks
from facilitator.verify.reviewer import Ask

Stage = Literal["questions", "charter", "steps", "tests", "can't be built", "done"]
Work = Literal[
    "", "reading your idea", "looking for more questions", "going over your answers",
    "writing the charter", "making the steps", "writing the tests",
]  # fmt: skip


class Refused(Exception):
    """What was asked for is not done, and this says why, in words for the owner."""


class Choice(Part):
    """Something else than we suggested. It is not in the charter yet."""

    question: Question
    said: Said


class Pair(Part):
    """Two lines that were looked at together."""

    lines: tuple[str, ...]  # Only one, if both say the same.
    case: str | None  # What they leave open, or nothing. None if they have to be looked at again.
    once: bool  # They did leave something open before.


class Draft(Part):
    """All that is kept between two moments. The signed files are apart from it."""

    form: Literal[1] = 1
    idea: str
    model: str
    source: str = ""  # Whatever else the replies depend on, such as the script of an example.
    batches: tuple[Batch, ...] = ()
    answers: tuple[Said, ...] = ()
    details_left: int | None = None  # The batch whose details the owner left to us.
    pairs: tuple[Pair, ...] = ()
    own: tuple[tuple[str, str, str], ...] = ()  # An old line, the owner's words, and their test.
    written: Charter | None = None  # As the model wrote it, before the owner's own words.
    now: Charter | None = None  # As the owner reads it, or signed it.
    choices: tuple[Choice, ...] = ()
    kept: tuple[str, ...] = ()
    steps: Steps | None = None
    earlier: tuple[str, ...] = ()  # Steps that were signed before a change. Equal ones stay signed.
    remarks: tuple[str, ...] = ()
    signed: bool = False  # A signed charter was saved, maybe before a later change.
    # All of it is signed. In an idea from before the tests in code, that was without them.
    planned: bool = False
    tests: Examples | None = None
    tests_before: Examples | None = None  # Those from before a change. Equal ones stay.


def draft_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}-draft.json")


def steps_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}-steps.json")


def tests_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}-tests.json")


def signed_path(path: Path) -> Path:
    return path.with_name(f"{path.stem}-signed.jsonl")


class Signed(Part):
    """One line of the list of all that was signed. It is no signature itself, only a trace."""

    at: datetime
    what: str
    where: str


def _signed(path: Path) -> list[Signed | None]:
    """None for a line that can't be read, for example because the power went while it was written.
    An idea must not stay closed because of that."""
    some = list[Signed | None]()
    file = signed_path(path)
    for row in file.read_text(errors="replace").splitlines() if file.exists() else []:
        try:
            some.append(Signed.model_validate_json(row))
        except ValidationError:
            some.append(None)
    return some


def signed_so_far(path: Path) -> list[str]:
    """For the owner, so that they notice a signature that isn't theirs."""
    return [
        f"{one.what}: {one.at:%d %B %Y at %H:%M}, {one.where}." if one
        else "A line of this list can't be read."
        for one in _signed(path)
    ]  # fmt: skip


def signed_when(path: Path) -> str:
    """The same in one line, for the moment before it is built. Empty if there is no list."""
    some = [one for one in _signed(path) if one]
    if not some:
        return ""
    places = [f"{sum(one.where == where for one in some)} {where}"
              for where in dict.fromkeys(one.where for one in some)]  # fmt: skip
    first, last = (f"{one.at:%d %B %Y at %H:%M}" for one in (some[0], some[-1]))
    return (
        f"The list of what was signed there goes from {first} to {last}: {' and '.join(places)}. "
        "If that wasn't you, stop here."
    )


@contextmanager
def only_one(path: Path, where: str) -> Iterator[None]:
    """`where` is where the owner sees it, such as "in a terminal". It ends with the process."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.with_suffix(".lock").open("a+") as file:
        try:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            file.seek(0)
            who = file.read().strip() or "somewhere else"
            text = f"This idea is already open {who}. Close it there first. Nothing was changed."
            raise Refused(text) from None
        file.truncate(0)
        file.write(f"{where}, since {datetime.now():%H:%M} (process {os.getpid()})")
        file.flush()
        yield


class Desk:
    """`path` is where the signed charter goes. Use it inside `only_one`."""

    run: Run = staticmethod(run_requirement_checks)  # Tries the tests, in the container.
    where = "in the terminal"  # Where the owner signs, for the list of what was signed.
    tell: Callable[[notices.Kind], object] = staticmethod(notices.send)

    def __init__(self, path: Path, ask: Ask, draft: Draft, *, resumed: bool = False) -> None:
        self.path, self.ask, self.draft, self.resumed = path, ask, draft, resumed
        self.question: Question | None = None
        self._settle()

    @classmethod
    def opened(cls, path: Path, ask: Ask, new: Draft, *, again: bool = False) -> Desk:
        """Goes on with what is kept for this idea, or begins it. An old one is put aside, and
        never deleted."""
        at = draft_path(path)
        if at.exists():
            try:
                old = Draft.model_validate_json(at.read_text())
            except ValidationError as error:
                if not again:
                    raise Refused(
                        f"What was kept of this idea can't be read: {at}. Begin it again to put "
                        "that file aside."
                    ) from error
                old = None
            same = old and (old.idea, old.model, old.source) == (new.idea, new.model, new.source)
            if old and same and not again:
                return cls(path, ask, old, resumed=True)
            n = 1
            while (aside := at.with_name(f"{at.stem}-{n}.json")).exists():
                n += 1
            at.rename(aside)
        desk = cls(path, ask, new)
        desk._keep()
        return desk

    # --- Where it stands. ---

    @property
    def talk(self) -> Talk:
        return Talk(batches=self.draft.batches, answers=self.draft.answers)

    @property
    def work(self) -> Work:
        """What the model has to do before the owner is needed again. Empty if it is their turn."""
        now = self.draft
        if not now.batches:
            return "reading your idea"
        if self.question:
            return ""
        if now.batches[0].more:
            return "looking for more questions"
        if len(now.batches) == 1:
            return "going over your answers"
        if now.now is None or (now.choices and not self.undecided()):
            return "writing the charter"
        if self.stage == "steps" and now.steps is None:
            return "making the steps"
        if self.stage == "tests" and now.tests is None:
            return "writing the tests"
        return ""

    @property
    def stage(self) -> Stage:
        now = self.draft
        if len(now.batches) < 2 or self.question:
            return "questions"
        if now.now is None or not now.now.signature:
            return "charter"
        if any(one.beyond for one in now.now.lines):
            return "can't be built"
        whole = now.steps and now.steps.steps and not steps.unsigned(now.steps, now.now)
        return "steps" if not whole else "done" if now.planned else "tests"

    @property
    def charter(self) -> Charter:
        if self.draft.now is None:
            raise Refused("There is no charter yet.")
        return self.draft.now

    @property
    def steps(self) -> Steps:
        if self.draft.steps is None:
            raise Refused("There are no steps yet.")
        return self.draft.steps

    @property
    def tests(self) -> Examples:
        if self.draft.tests is None:
            raise Refused("There are no tests yet.")
        return self.draft.tests

    def undecided(self) -> list[Line]:
        """Lines that still need the owner: neither kept, nor chosen differently."""
        if self.draft.now is None:
            return []
        chosen = {one.question.id for one in self.draft.choices}
        return [
            one
            for one in charter.undecided(self.draft.now)
            if not {two.question.id for two in charter.open_to(one, self.draft.now)} <= chosen
        ]

    # --- What the model does. ---

    async def go_on(self) -> list[str]:
        """Does the one thing that `work` names. Returns what the owner should be told."""
        now, seen = self.draft, Seen()
        for one in now.pairs:
            pair = frozenset(one.lines)
            seen.found |= {pair: one.case} if one.case is not None else {}
            seen.once |= {pair} if one.once else set()
        match self.work:
            case "reading your idea":
                first = await ask_first(now.idea, self.ask, now.model)
                self._keep(batches=(first,))
            case "looking for more questions":
                return self.take(await ask_more(now.idea, now.batches[0], self.ask))
            case "going over your answers":
                second = await go_over(self.talk, self.ask, seen=seen)
                self._keep(batches=(*now.batches, second), pairs=_pairs(seen))
            case "writing the charter":
                await self._write(seen)
            case "making the steps":
                made = await steps.cut(self.charter, self.ask, remarks=now.remarks)
                self._keep(steps=made.model_copy(update={"signed": now.earlier}))
            case "writing the tests":
                before = now.tests_before
                some = await examples.write(
                    self.charter, self.steps, self.ask, self.run, before=before
                )
                self._keep(tests=some)
            case "":
                return []
        return self._settle()

    def more(self) -> Coroutine[Any, Any, Batch] | None:
        """The rest of the first questions, if we still look for some. It can be worked out while
        the owner answers: it changes nothing here. Hand what comes of it to `take`."""
        first = self.draft.batches[0] if self.draft.batches else None
        return ask_more(self.draft.idea, first, self.ask) if first and first.more else None

    def take(self, whole: Batch) -> list[str]:
        """The first questions with the ones that were added. No answer is lost by it."""
        first, *others = self.draft.batches
        seen = len(first.questions)
        if not first.more or whole.more or whole.questions[:seen] != first.questions:
            raise ValueError("these questions don't go on from the ones that the owner has seen")
        self._keep(batches=(whole, *others))
        return self._settle()

    async def _write(self, seen: Seen) -> None:
        if self.draft.written is None or self.draft.now is not None:
            # Nothing is changed before the new charter is there. Whoever stops now loses nothing.
            talk = self._decided()
            made = await charter.draft(talk, self.ask, seen=seen)
            self._keep(
                batches=talk.batches, answers=talk.answers, choices=(), kept=(), now=None,
                written=made, pairs=_pairs(seen),
            )  # fmt: skip
        else:
            made = self.draft.written
        own = {old: Own(text, test) for old, text, test in self.draft.own}
        now = await charter.reworded(made, own, self.ask, seen=seen)
        self._keep(now=now.model_copy(update={"kept": self.draft.kept}), pairs=_pairs(seen))

    def _decided(self) -> Talk:
        """With every decision about a line as an answer of the owner's, so that it stays."""
        talk, now = self.talk, self.draft.now
        chosen = {one.question.id: one.said for one in self.draft.choices}
        for choice in self.draft.choices:
            talk = talk.decided_later(choice.question, choice.said)
        for line in now.lines if now else ():
            if now and charter.mark(line, now) in self.draft.kept:
                for one in charter.open_to(line, now):
                    if one.question.id not in chosen:
                        chosen[one.question.id] = kept = Said(
                            question=one.question.id, how="option", option=one.option,
                            words=one.question.options[one.option - 1],
                        )  # fmt: skip
                        talk = talk.decided_later(one.question, kept)
        return talk

    # --- What the owner does with a question. ---

    def said(self) -> dict[str, Said]:
        return self.talk.all_said()

    def answer(self, id: str, typed: str) -> list[str]:
        if self.question is None or self.question.id != id:
            raise Refused("This question is not the one that is open now.")
        said = {one.question: one for one in self.draft.answers}
        reply = answers.reply(self.question, typed, said)
        change = dict[str, object]()
        if reply.details:
            change["details_left"] = len(self.draft.batches) - 1
        if reply.said:
            change["answers"] = (*self.draft.answers, reply.said)
        self._keep(**change)
        return [*reply.tell, *self._settle()]

    def change(self, id: str) -> list[str]:
        """Takes one answer back, and all that was asked because of it. The rest stays."""
        if id not in self.talk.questions():
            raise Refused(f"There is no question {id[1:]}.")
        talk = self._decided().without(id)
        self._keep(
            batches=talk.batches, answers=talk.answers, details_left=None, choices=(), kept=(),
            written=None, now=None, steps=None, remarks=(), earlier=self._signed_steps(),
            planned=False, tests=None, tests_before=self._tests(),
        )  # fmt: skip
        return self._settle()

    # --- What the owner does with the charter. ---

    def _open_charter(self) -> Charter:
        if self.charter.signature:
            raise Refused("The charter is signed. Go back to it first, to change something.")
        return self.charter

    def _line(self, number: int) -> Line:
        for one in self._open_charter().lines:
            if one.number == number:
                return one
        raise Refused(f"There is no line {number}.")

    def suggestions(self, number: int) -> tuple[Ours, ...]:
        """What a line rests on that we never asked about, so that the owner can choose."""
        now = self._open_charter()
        line = next((one for one in now.lines if one.number == number), None)
        ours = tuple(one for one in now.ours if line and one.question.id in line.places)
        if not ours:
            raise Refused(
                f"Line {number} rests on no such suggestion. Try fix, or change and a question."
            )
        return ours

    def keep(self, number: int) -> None:
        """What we suggested in this line is what the owner wants."""
        line, now = self._line(number), self.charter
        if line.group != "decide":
            raise Refused(f"Line {number} doesn't ask for a decision.")
        mine = {one.question.id for one in charter.open_to(line, now)}
        self._keep(
            choices=tuple(one for one in self.draft.choices if one.question.id not in mine),
            kept=tuple(dict.fromkeys((*self.draft.kept, charter.mark(line, now)))),
        )
        self._show_kept()

    def choose(self, number: int, id: str, typed: str) -> list[str]:
        """Something else than we suggested. `id` is one of the `suggestions` of this line."""
        one = next((one for one in self.suggestions(number) if one.question.id == id), None)
        if one is None:
            raise Refused(f"Line {number} doesn't rest on this.")
        heard = understood(one.question, typed, self.said())
        if isinstance(heard, str):
            raise Refused(heard)
        if heard.how == "later":
            if number in [line.number for line in self.undecided()]:
                return [f"Then line {number} still needs your decision."]
            return ["Then it stays as we suggested."]
        others = tuple(two for two in self.draft.choices if two.question.id != id)
        now = self.charter
        gone = {charter.mark(line, now) for line in now.lines if id in line.places}
        self._keep(
            choices=(*others, Choice(question=one.question, said=heard)),
            kept=tuple(mark for mark in self.draft.kept if mark not in gone),
        )
        self._show_kept()
        return [care] if (care := answers.take_care(heard)) else []

    def _show_kept(self) -> None:
        self._keep(now=self.charter.model_copy(update={"kept": self.draft.kept}))

    def fix(self, number: int, words: str, test: str) -> None:
        line = self._line(number)
        first = next((old for old, new, _ in self.draft.own if new == line.text), line.text)
        self._write_own(first, words, test)

    def add(self, words: str, test: str) -> None:
        self._open_charter()
        self._write_own("", words, test)

    def _write_own(self, old: str, words: str, test: str) -> None:
        words, test = shown(words), shown(test)
        if not plain(words):
            raise Refused("Enter changes nothing.")
        own = {one: (new, how) for one, new, how in self.draft.own}
        own[old or words] = (words, test if plain(test) else "")
        self._keep(own=tuple((one, *new) for one, new in own.items()), now=None)

    def sign_charter(self, seen: str) -> None:
        """Only the owner may cause this. `seen` is the digest of the charter that they read."""
        now = self._open_charter()
        if seen != now.digest():
            raise Refused("The charter has changed since you read it, so nothing is signed.")
        try:
            signed = charter.sign(now)
        except ValueError as error:
            raise Refused(str(error)) from error
        charter.save(self.path, signed)
        # Steps and tests for an older charter no longer count.
        for old in (steps_path(self.path), tests_path(self.path)):
            old.unlink(missing_ok=True)
            old.with_suffix(".txt").unlink(missing_ok=True)
        self._keep(
            now=signed, signed=True, planned=False, steps=None, remarks=(), tests=None,
            tests_before=self._tests(),
        )  # fmt: skip
        self._trace(f"The charter with {len(signed.lines)} lines")

    def _trace(self, what: str) -> None:
        one = Signed(at=datetime.now().replace(microsecond=0), what=what, where=self.where)
        with signed_path(self.path).open("a") as file:
            file.write(one.model_dump_json() + "\n")
        self.tell("signed")

    # --- What the owner does with the steps. ---

    def _tests(self) -> Examples | None:
        return self.draft.tests or self.draft.tests_before

    def _signed_steps(self) -> tuple[str, ...]:
        return self.draft.steps.signed if self.draft.steps else self.draft.earlier

    def sign_step(self, number: int, seen: str) -> list[int]:
        """Only the owner may cause this. `seen` is the digest of the step that they read. Returns
        the numbers that are left."""
        now, made = self.steps, self.charter
        if reason := steps.why_not(now, number):
            raise Refused(f"step {number} can't be signed: {reason}")
        if seen != steps.digest(now.steps[number - 1], made):
            raise Refused(f"Step {number} has changed since you read it, so nothing is signed.")
        new = not steps.is_signed(now.steps[number - 1], now, made)
        now = steps.sign(now, number, made)
        left = steps.unsigned(now, made)
        if not left and now.steps:
            steps.save(steps_path(self.path), now, made)
        self._keep(steps=now)
        if new:
            self._trace(f"Step {number}")
        return left

    def wrong(self, number: int, words: str) -> None:
        """The model makes new steps, with what the owner said about this one."""
        now, words = self.steps, shown(words)
        if not 1 <= number <= len(now.steps):
            raise Refused(f"There is no step {number}.")
        if not plain(words):
            raise Refused("Enter changes nothing.")
        remark = f'about "{now.steps[number - 1].title}": {words}'
        self._keep(steps=None, earlier=now.signed, remarks=(*self.draft.remarks, remark))

    def answer_open(self, number: int) -> list[str]:
        """A question that the owner had left open, asked again before a step that needs it."""
        if f"Q{number}" not in dict(self.charter.left_open):
            raise Refused(f"Question {number} is not open.")
        return self.change(f"Q{number}")

    def back(self) -> None:
        """To the charter. It has to be signed again, and the steps are made again."""
        now = self.charter.model_copy(update={"signature": ""})
        self._keep(
            now=now, steps=None, remarks=(), earlier=self._signed_steps(), planned=False,
            tests=None, tests_before=self._tests(),
        )  # fmt: skip

    # --- What the owner does with the tests in code. ---

    def decide_test(self, line: int, take: bool, seen: str) -> list[int]:
        """Only the owner may cause this. `seen` is the digest of the page that they read. Returns
        the lines that still need them."""
        self._same_tests(seen)
        try:
            now = examples.decide(self.tests, line, take)
        except ValueError as error:
            raise Refused(str(error)) from error
        self._keep(tests=now)
        return examples.undecided(now)

    def sign_tests(self, seen: str) -> None:
        """Only the owner may cause this. All of them at once, with what they decided."""
        self._same_tests(seen)
        try:
            now = examples.sign(self.tests)
        except ValueError as error:
            raise Refused(str(error)) from error
        examples.save(tests_path(self.path), now, self.steps)
        self._keep(tests=now, planned=True)
        self._trace("The tests in code")

    def _same_tests(self, seen: str) -> None:
        if self.stage != "tests":
            raise Refused("The tests are not what is open now.")
        if seen != self.tests.digest():
            raise Refused("The tests have changed since you read them, so nothing is signed.")

    # --- Keeping it. ---

    def _settle(self) -> list[str]:
        """Goes through the questions up to the next one that needs the owner."""
        said, told = self.draft.answers, list[str]()
        self.question = None
        for n, batch in enumerate(self.draft.batches):
            said, more, self.question = answers.settled(batch, said, n == self.draft.details_left)
            told += more
            if self.question:
                break
        if said != self.draft.answers:
            self._keep(answers=said)
        return told

    def _keep(self, **change: object) -> None:
        self.draft = self.draft.model_copy(update=change)
        path = draft_path(self.path)
        path.parent.mkdir(parents=True, exist_ok=True)
        part = path.with_name(f"{path.name}.part")
        with os.fdopen(os.open(part, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as file:
            file.write(self.draft.model_dump_json(indent=1) + "\n")
        part.replace(path)


class _Look(Desk):
    """Where an idea stands. It writes nothing, so it needs no lock and no model."""

    def __init__(self, path: Path, draft: Draft) -> None:
        async def nobody(*_: object) -> dict[str, Any]:
            raise RuntimeError("no model is asked while somebody only looks")

        super().__init__(path, nobody, draft)

    def _keep(self, **change: object) -> None:
        self.draft = self.draft.model_copy(update=change)


def look(draft: Path) -> Desk:
    """What is kept of an idea, only to be read."""
    return _Look(draft, Draft.model_validate_json(draft.read_text()))


def _pairs(seen: Seen) -> tuple[Pair, ...]:
    both = [*seen.found, *(pair for pair in seen.once if pair not in seen.found)]
    return tuple(
        Pair(lines=tuple(sorted(pair)), case=seen.found.get(pair), once=pair in seen.once)
        for pair in both
    )
