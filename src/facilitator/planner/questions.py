"""Asks the owner what their idea leaves open: at most ten questions, in one batch.

A model looks at the idea several times, each time for one thing: what is not said at all, what
contradicts itself, which words can mean two things, which cases nobody mentioned, and where the
usual way may not be the owner's. Plain code does the rest:

- **Words that the owner did not write are not theirs.** A question that quotes them is thrown out.
- **A contradiction between two real sentences always reaches the owner,** before anything else,
  with both sentences. It is never folded into another question or taken as answered. If the model's
  question about it can't be used, code asks in its own words and suggests nothing.
- **What the idea already answers is not asked,** if the model can show the words that answer it.
- **A very vague idea gets only the basic questions.** Details would rest on our guess of what it is
  for.
- **Nothing is lost in silence.** The page lists what was not asked and why, what was thrown out,
  and what could not be looked for.
- **More than ten:** the rest are listed with the suggested answer. The owner sees each of them
  again in the charter, marked as a suggestion and not as their words.

A suggestion is only ever a suggestion. Pressing Enter is no answer, and neither is "yes".

What it can't do: notice a gap or a contradiction that the model does not see. How many it finds
has not been measured. See the research plan, "Understand the brief".
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, get_args

from pydantic import Field, ValidationError

from facilitator.planner.idea import Part, Quote, plain, real, sentences, shown
from facilitator.verify.reviewer import Ask, NoAnswer

MOST = 10
TOO_OPEN = 3  # With so many basics open, only those are asked.
SCRIPTED = "scripted"  # The name of a model that is no model: its replies were written by hand.

Kind = Literal["contradiction", "vague", "missing", "habit"]
HEADING: dict[Kind, str] = {
    "contradiction": "You wrote two things that can't both hold",
    "vague": "This can mean more than one thing",
    "missing": "Not said yet",
    "habit": "Usually done one way. Is it your way?",
}
Matters = Literal["useless", "wrong", "comfort"]
WEIGHT: tuple[Matters, ...] = get_args(Matters)  # The gravest first.

# What every idea has to say before anything can be built. The first is asked before the others.
BASICS = {
    "purpose": "what it should do for the person who uses it",
    "people": "who will use it",
    "input": "what they give it, type in or show it",
    "output": "what they get from it or see",
    "memory": "what it has to remember from one use to the next",
    "place": "where it runs and how it is used, such as in a terminal or in a browser",
}


class Condition(Part):
    """Asked only if an earlier question got one of these answers."""

    question: str
    options: tuple[int, ...] = Field(min_length=1)


class Question(Part):
    id: str = ""
    kind: Kind
    text: str
    options: tuple[str, ...] = Field(min_length=2, max_length=4)
    suggested: int | None  # Counted from 1. None: only the owner can know.
    reason: str = Field(min_length=1)
    matters: Matters
    about: tuple[Quote, ...] = ()
    basic: str = ""  # Which of BASICS it asks for, if it does.
    only_if: Condition | None = None


class NotAsked(Part):
    text: str
    why: str


class Batch(Part):
    """Everything that came of looking at one idea."""

    idea: tuple[str, ...]
    model: str
    questions: tuple[Question, ...] = Field(max_length=MOST)
    later: tuple[Question, ...] = ()  # There was no room for these. The suggestion is used.
    answered: tuple[NotAsked, ...] = ()  # The idea says it already, in the words given.
    folded: tuple[NotAsked, ...] = ()  # The same decision as another question, which is named.
    too_early: tuple[str, ...] = ()  # Not looked for, because the idea is still too open.
    thrown_out: tuple[NotAsked, ...] = ()
    still_open: tuple[str, ...] = ()  # Has to be known, and no usable question was found for it.
    not_looked: tuple[str, ...] = ()  # The model gave no usable reply when asked for this.


# --- What the model is asked. ---

_TEXT = {"type": "string"}
_NUMBER = {"type": "integer"}
_QUOTE = {
    "type": "object",
    "properties": {"sentence": _NUMBER, "words": _TEXT},
    "required": ["sentence", "words"],
}
_ONE: dict[str, Any] = {
    "type": "object",
    "properties": {
        "question": _TEXT,
        "options": {"type": "array", "items": _TEXT},
        "suggested": _NUMBER,
        "reason": _TEXT,
        "matters": {"type": "string", "enum": list(WEIGHT)},
        "about": {"type": "array", "items": _QUOTE},
        "only_if": {
            "type": "object",
            "properties": {
                "question": _NUMBER,
                "options": {"type": "array", "items": _NUMBER},
            },
        },
    },
    "required": ["question", "options", "suggested", "reason", "matters", "about"],
}


def _list(title: str, key: str, item: dict[str, Any]) -> dict[str, Any]:
    return {
        "title": title,
        "type": "object",
        "properties": {key: {"type": "array", "items": item}},
        "required": [key],
    }


def _with(name: str, values: dict[str, Any]) -> dict[str, Any]:
    return _ONE | {
        "properties": {name: values, **_ONE["properties"]},
        "required": [name, *_ONE["required"]],
    }


_BASICS = _list(
    "basics",
    "basics",
    {
        "type": "object",
        "properties": {
            "name": {"type": "string", "enum": list(BASICS)},
            "sentence": _NUMBER,
            "words": _TEXT,
        },
        "required": ["name", "sentence", "words"],
    },
)
_SAME = _list("same", "groups", {"type": "array", "items": _NUMBER})
_SAID = _list(
    "said",
    "answers",
    {
        "type": "object",
        "properties": {"question": _NUMBER, "sentence": _NUMBER, "words": _TEXT},
        "required": ["question", "sentence", "words"],
    },
)

_START = """Somebody wants a small program and has described it in their own words. They are no \
programmer. Here is all that they wrote, with the sentences numbered:

{idea}

"""

_FORM = """
For each question give:
- question: one plain question to that person, of at most 30 words, with one question mark at the \
end. Use no technical word that they did not use.
- options: 2 to 4 different answers that a sensible person could want, each of at most 25 words. \
Each has to make sense by itself, in any order. Give an example with values where that makes it \
clearer. Leave out "other".
- suggested: the number of the option that you would take, counted from 1.
- reason: why you would take it, for this person and this idea, in at most 40 words. "It is \
common" is no reason. Do not name an option by its number or place, because the order will change.
- matters: "useless" if the program would be of no use to them with the wrong answer, "wrong" if \
some of its results would be wrong, "comfort" if it would only be less pleasant to use.
- about: the words of theirs that the question is about. Give the number of the sentence, and up \
to 20 words copied exactly from it.
- only_if: leave this out, unless the question makes sense only after a certain answer to one of \
the questions that will already be asked. Then give the number of that question, and the numbers \
of those answers.

These questions will already be asked. Do not ask for the same decision again:
{known}"""

_ASK_BASICS = (
    _START
    + """Which sentence says each of these things?
{basics}

For each one give its name, the number of the sentence that says it, and the words that say it, \
copied exactly. If no sentence says it, give 0 and no words. Do not guess: "it is clear from the \
context" means that no sentence says it."""
)
_ASK_OPEN = (
    _START
    + """They did not say these things:
{basics}

Write exactly one question about each, in that order, with its name. Word each one so that it \
makes sense whatever they answer to the others."""
    + _FORM
    + "\nWhere they wrote nothing that the question is about, leave `about` empty."
)
LOOK: dict[Kind, tuple[str, str]] = {
    "contradiction": (
        "sentences that contradict each other",
        """Which of their sentences can't both hold? Look at each pair, and also inside single \
sentences. Two sentences contradict each other if there is a case in which following one breaks \
the other. An exception that they state themselves is no contradiction.

Write one question about each contradiction. In `about`, quote both sides. Do not decide for them: \
the options have to include each side. You may add one that keeps both, if there is a way. If \
there is none, an empty list is a good answer.""",
    ),
    "vague": (
        "words that can mean two things",
        """Which words of theirs can be read in two ways that would lead to different programs? \
Only list words where two sensible people would build different things. An empty list is a good \
answer.

Write one question about each. The options are the different readings, with an example of each.""",
    ),
    "missing": (
        "cases that nobody mentioned",
        """What would a programmer have to guess while building this? Think of what happens at the \
edges: the first use, nothing there yet, two things at once, something entered wrongly, something \
that changes later, something that can't be divided evenly, somebody who leaves. Only list a case \
if it will really come up and if the answer changes what the program does. An empty list is a good \
answer.

Write one question about each. In `about`, quote the sentence that the case belongs to.""",
    ),
    "habit": (
        "places where the usual way may not be yours",
        """Where would most programmers simply do it the usual way, although this person may want \
something else and would only notice afterwards? An empty list is a good answer.

Write one question about each, with the usual way as one of the options. In `about`, quote the \
sentence that it belongs to.""",
    ),
}
_ASK_MEND = (
    _START
    + """These questions about it could not be used:

{broken}

Write each of them again without the fault that is named, in the same order. Keep what it asks."""
    + _FORM
)
_ASK_SAME = """These questions to one person came from different readings of one text, so some may \
ask for the same decision:

{listed}

List the groups of numbers that ask for the same decision. Two questions ask for the same one only \
if every answer to the first also answers the second. Leave out questions that stand alone."""
_ASK_SAID = (
    _START
    + """These questions are about to be asked:

{listed}

For each one, look whether they have already answered it. Give the number of the question, the \
number of the sentence that answers it, and the words that do, copied exactly. The words have to \
settle it, and not only be about the same thing. Leave out every question that is still open."""
)


# --- What code makes of the replies. ---


def _rows(reply: Mapping[str, Any], key: str) -> list[Any]:
    rows = reply.get(key)
    if not isinstance(rows, list):
        raise NoAnswer(f"the reply has no list called {key}")
    return rows


def _text(row: Any) -> str:
    said = shown(str(row.get("question", ""))) if isinstance(row, dict) else ""
    return said[:300] or "(no text)"


def _long(text: str, most: int) -> bool:
    return len(text.split()) > most


def _overlap(one: Quote, other: Quote) -> bool:
    a, b = plain(one.words), plain(other.words)
    return one.sentence == other.sentence and (a in b or b in a)


_PLACE = re.compile(
    r"\b(?:first|second|third|fourth|last) (?:option|answer|choice|one)\b"
    r"|\b(?:option|answer|choice) (?:[1-4]|[a-d])\b",
    re.IGNORECASE,
)
_OTHER = {"other", "somethingelse", "noneofthese", "noneoftheabove", "idontknow"}


def _mixed(options: list[str]) -> list[str]:
    """In an order that says nothing. A model puts its favourite first, and an owner who sees "We
    suggest a" ten times soon types it without reading."""
    return sorted(options, key=lambda one: hashlib.sha256(one.encode()).digest())


def _made(raw: Any, kind: Kind, idea: tuple[str, ...], basic: str = "") -> Question | str:
    """A question that can be asked, or what is wrong with it."""
    if not isinstance(raw, dict):
        return "it is not in the form that was asked for"
    listed = raw.get("options")
    offered = [shown(str(one)) for one in listed] if isinstance(listed, list) else []
    pick = raw.get("suggested")
    if not isinstance(pick, int) or not 1 <= pick <= len(offered):
        return "the suggested answer is none of the options"
    best = offered[pick - 1]
    options = _mixed([one for one in offered if plain(one) not in _OTHER])
    if best not in options:
        return 'the suggested answer is no answer, but only "other"'
    try:
        made = Question(
            kind=kind,
            text=shown(str(raw.get("question", ""))),
            options=tuple(options),
            suggested=options.index(best) + 1,
            reason=shown(str(raw.get("reason", ""))),
            matters=raw.get("matters"),  # type: ignore[arg-type]
            about=tuple(
                Quote(sentence=one["sentence"], words=shown(one["words"]))
                for one in raw.get("about") or ()
            ),
            basic=basic,
        )
    except (ValidationError, KeyError, TypeError, AttributeError):
        return "it is not in the form that was asked for, or does not have 2 to 4 options"
    if invented := [one.words for one in made.about if not real(one, idea)]:
        return f'it quotes words that are not in that sentence: "{invented[0]}"'
    if not made.about and not basic:
        return "it does not say which words it is about"
    if made.text.count("?") != 1 or not made.text.endswith("?"):
        return "it is not one single question"
    if len({plain(one) for one in options}) < len(options):
        return "two of its options are the same"
    if _long(made.text, 40) or any(_long(one, 35) for one in options) or _long(made.reason, 55):
        return "it is too long to be read easily"
    if _PLACE.search(made.reason):
        return "its reason names an option by its place, and the order has changed"
    if plain(made.reason) in {plain(one) for one in (*options, made.text)}:
        return "its reason only repeats the answer or the question"
    if kind == "contradiction" and not _two_sides(made.about):
        return "it does not quote two sides that contradict each other"
    return made


def _two_sides(about: Sequence[Quote]) -> bool:
    return any(not _overlap(a, b) for i, a in enumerate(about) for b in about[i + 1 :])


def _in_our_words(raw: Any, idea: tuple[str, ...]) -> Question | None:
    """A contradiction whose question can't be used, if the two sides are really the owner's."""
    about: list[Quote] = []
    for one in raw.get("about") or () if isinstance(raw, dict) else ():
        try:
            quote = Quote(sentence=one["sentence"], words=shown(one["words"]))
        except (ValidationError, KeyError, TypeError, AttributeError):
            continue
        if real(quote, idea) and not any(_overlap(quote, old) for old in about):
            about.append(quote)
    if len(about) < 2:
        return None
    return Question(
        kind="contradiction",
        text="Which of these do you mean?",
        options=tuple(f'"{one.words}"' for one in about[:4]),
        suggested=None,
        reason="Both are your own words, and we found nothing else in your text that settles it.",
        matters="useless",
        about=tuple(about[:4]),
    )


@dataclass
class _Found:
    """A question on its way to the owner. `after` is the one whose answer it depends on."""

    question: Question
    after: _Found | None = None
    when: tuple[int, ...] = ()
    into: _Found | None = None  # The one that it was folded into.


@dataclass
class _Looking:
    ask: Ask
    idea: tuple[str, ...]
    seed: int
    found: list[_Found] = field(default_factory=list)
    answered: list[NotAsked] = field(default_factory=list)
    folded: list[tuple[str, _Found]] = field(default_factory=list)
    thrown_out: list[NotAsked] = field(default_factory=list)
    still_open: list[str] = field(default_factory=list)
    not_looked: list[str] = field(default_factory=list)

    def told(self, template: str, **more: str) -> str:
        numbered = "\n".join(f"{n}. {one}" for n, one in enumerate(self.idea, 1))
        return template.format(idea=numbered, known=self.known() or "(none yet)", **more)

    def known(self) -> str:
        return "\n".join(
            f"{n}. {one.question.text} "
            + " ".join(f"({m}) {option}" for m, option in enumerate(one.question.options, 1))
            for n, one in enumerate(self.found, 1)
        )

    async def basics(self) -> list[str]:
        """What the idea has to say and does not. Code decides that, by the words shown."""
        listed = "\n".join(f"- {name}: {what}" for name, what in BASICS.items())
        try:
            rows = _rows(
                await self.ask(self.told(_ASK_BASICS, basics=listed), _BASICS, self.seed), "basics"
            )
        except NoAnswer:
            self.not_looked.append("what every idea has to say")
            return []
        said = set()
        for row in rows:
            try:
                if real(Quote(sentence=row["sentence"], words=row["words"]), self.idea):
                    said.add(row["name"])
            except (ValidationError, KeyError, TypeError, AttributeError):
                continue  # Not shown, so it counts as not said.
        return [name for name in BASICS if name not in said]

    async def ask_open(self, names: list[str]) -> None:
        listed = "\n".join(f"- {name}: {BASICS[name]}" for name in names)
        schema = _list("open", "questions", _with("name", {"type": "string", "enum": list(names)}))
        try:
            rows = _rows(
                await self.ask(self.told(_ASK_OPEN, basics=listed), schema, self.seed), "questions"
            )
        except NoAnswer:
            rows = []
        mine = [row for row in rows if isinstance(row, dict) and row.get("name") in names]
        self.thrown_out += [
            NotAsked(text=_text(row), why="it asks for none of the things that are still open")
            for row in rows
            if row not in mine
        ]
        await self.take(mine, "missing", [str(row["name"]) for row in mine])
        asked = {one.question.basic for one in self.found}
        self.still_open += [BASICS[name] for name in names if name not in asked]

    async def look(self, kind: Kind) -> None:
        what, prompt = LOOK[kind]
        try:
            reply = await self.ask(
                self.told(_START + "{prompt}" + _FORM, prompt=prompt),
                _list(kind, "questions", _ONE),
                self.seed,
            )
            rows = _rows(reply, "questions")
        except NoAnswer:
            self.not_looked.append(what)
            return
        await self.take(rows, kind, [""] * len(rows))

    async def take(self, rows: list[Any], kind: Kind, basics: list[str]) -> None:
        """Keep what can be asked. What can't is asked for once more, with the fault named."""
        made = [_made(row, kind, self.idea, name) for row, name in zip(rows, basics, strict=True)]
        broken = [n for n, one in enumerate(made) if isinstance(one, str)]
        if broken:
            again = await self.mend([(rows[n], str(made[n])) for n in broken], kind)
            # With one missing, nobody can say which belongs to which.
            for n, row in zip(broken, again, strict=True) if len(again) == len(broken) else ():
                better = _made(row, kind, self.idea, basics[n])
                if isinstance(better, Question):
                    made[n] = better
        kept = list[_Found]()
        for n, one in enumerate(made):
            if isinstance(one, str) and kind == "contradiction":
                one = _in_our_words(rows[n], self.idea) or one
            if isinstance(one, str):
                self.thrown_out.append(NotAsked(text=_text(rows[n]), why=one))
                continue
            kept.append(_Found(one))
            if condition := _condition(rows[n], self.found):
                kept[-1].after, kept[-1].when = condition
        self.found += kept

    async def mend(self, broken: list[tuple[Any, str]], kind: Kind) -> list[Any]:
        listed = "\n\n".join(
            f"{n}. {json.dumps(row, ensure_ascii=False)}\nThe fault: {why}."
            for n, (row, why) in enumerate(broken, 1)
        )
        try:
            return _rows(
                await self.ask(
                    self.told(_ASK_MEND, broken=listed),
                    _list(f"mend {kind}", "questions", _ONE),
                    self.seed,
                ),
                "questions",
            )
        except NoAnswer:
            return []

    async def fold(self) -> None:
        """Questions for the same decision become one: the one that matters most."""
        groups: list[list[int]] = []
        texts: dict[str, int] = {}
        for n, one in enumerate(self.found):
            first = texts.setdefault(plain(one.question.text), n)
            if first != n:
                groups.append([first, n])
        if len(self.found) > 1:
            try:
                rows = _rows(
                    await self.ask(_ASK_SAME.format(listed=self.known()), _SAME, self.seed),
                    "groups",
                )
                groups += [
                    [n - 1 for n in row if isinstance(n, int)]
                    for row in rows
                    if isinstance(row, list)
                ]
            except NoAnswer:
                pass  # The owner sees the repeats instead.
        for group in groups:
            some = [self.found[n] for n in sorted(set(group)) if 0 <= n < len(self.found)]
            some = [one for one in some if one.into is None]
            # A contradiction is never folded away: each one needs both of its sides seen.
            others = [one for one in some if one.question.kind != "contradiction"]
            if len(some) < 2 or not others:
                continue
            best = min(some, key=_weight)
            for one in others:
                if one is not best:
                    one.into = best
                    if (one.after, one.when) != (best.after, best.when):
                        best.after, best.when = None, ()  # One of them is needed in any case.
                    self.folded.append((one.question.text, best))
        self.found = [one for one in self.found if one.into is None]

    async def drop_answered(self) -> None:
        """Do not ask what the owner already wrote. The words have to be real, and new."""
        asked = [
            one
            for one in self.found
            if one.question.kind != "contradiction" and not one.question.basic
        ]
        if not asked:
            return
        listed = "\n".join(f"{n}. {one.question.text}" for n, one in enumerate(asked, 1))
        try:
            rows = _rows(
                await self.ask(self.told(_ASK_SAID, listed=listed), _SAID, self.seed), "answers"
            )
        except NoAnswer:
            self.not_looked.append("questions that you have already answered")
            return
        for row in rows:
            try:
                one = asked[row["question"] - 1] if row["question"] > 0 else None
                quote = Quote(sentence=row["sentence"], words=shown(row["words"]))
            except (ValidationError, KeyError, TypeError, IndexError, AttributeError):
                continue
            if one is None or one not in self.found or not real(quote, self.idea):
                continue
            if any(_overlap(quote, old) for old in one.question.about):
                continue  # The words that raised the question do not answer it.
            self.found.remove(one)
            self.answered.append(NotAsked(text=one.question.text, why=f'"{quote.words}"'))


def _condition(row: Any, known: Sequence[_Found]) -> tuple[_Found, tuple[int, ...]] | None:
    """The earlier question that a question depends on. Anything unclear: it is always asked."""
    said = row.get("only_if") if isinstance(row, dict) else None
    if not isinstance(said, dict):
        return None
    number, options = said.get("question"), said.get("options")
    if (
        not isinstance(number, int)
        or not 1 <= number <= len(known)
        or not isinstance(options, list)
    ):
        return None
    before = known[number - 1]
    many = len(before.question.options)
    when = tuple(sorted({n for n in options if isinstance(n, int) and 1 <= n <= many}))
    # A condition that every answer meets is none.
    return (before, when) if when and len(when) < many else None


def _weight(one: _Found) -> tuple[bool, bool, int, bool, int]:
    """The smallest comes first."""
    asked = one.question
    return (
        asked.kind != "contradiction",
        asked.basic != "purpose",
        WEIGHT.index(asked.matters),
        not asked.basic,
        get_args(Kind).index(asked.kind),
    )


def _in_order(found: Sequence[_Found]) -> list[_Found]:
    """What matters most first, and a question never before the one that it depends on."""
    waiting, ordered = sorted(found, key=_weight), list[_Found]()
    for one in found:
        while one.after is not None and one.after.into is not None:
            # Folded into another question, whose options are not the same ones: always ask.
            one.after, one.when = None, ()
        if one.after is not None and one.after not in found:
            one.after, one.when = None, ()
    while waiting:
        ready = next(one for one in waiting if one.after is None or one.after in ordered)
        waiting.remove(ready)
        ordered.append(ready)
    return ordered


def _last(one: _Found, names: Mapping[int, str]) -> str:
    """What the owner sees instead of a question that was folded into this one."""
    while one.into is not None:
        one = one.into
    return names.get(id(one), "")  # Empty if that one was taken as answered.


async def ask_about(text: str, ask: Ask, model: str, seed: int = 0) -> Batch:
    """At most ten questions about an idea, and an account of all that was not asked."""
    idea = sentences(text)
    looking = _Looking(ask, idea, seed)
    if names := await looking.basics():
        await looking.ask_open(names)
    # Details of something whose purpose nobody knows yet would be our guess, not the owner's idea.
    vague = "purpose" in names or len(names) >= TOO_OPEN
    for kind in LOOK:
        if kind == "contradiction" or not vague:
            await looking.look(kind)
    await looking.fold()
    await looking.drop_answered()
    ordered = _in_order(looking.found)
    names_of = {id(one): f"Q{n}" for n, one in enumerate(ordered, 1)}
    named = [
        one.question.model_copy(
            update={
                "id": names_of[id(one)],
                "only_if": one.after
                and Condition(question=names_of[id(one.after)], options=one.when),
            }
        )
        for one in ordered
    ]
    asked, rest = named[:MOST], named[MOST:]
    # A contradiction has no suggestion that may be used without asking.
    unasked = [one for one in rest if one.kind == "contradiction" or one.suggested is None]
    return Batch(
        idea=idea,
        model=model,
        questions=tuple(asked),
        later=tuple(one for one in rest if one not in unasked),
        answered=tuple(looking.answered),
        folded=tuple(
            NotAsked(text=text, why=_last(into, names_of)) for text, into in looking.folded
        ),
        too_early=tuple(LOOK[kind][0] for kind in LOOK if vague and kind != "contradiction"),
        thrown_out=tuple(looking.thrown_out),
        still_open=(
            *looking.still_open,
            *(
                "a contradiction: " + " / ".join(f'"{quote.words}"' for quote in one.about)
                for one in unasked
            ),
        ),
        not_looked=tuple(looking.not_looked),
    )
