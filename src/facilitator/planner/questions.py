"""Asks the owner what their idea leaves open: at most ten questions, in one batch or two.

A model looks at the idea several times, each time for one thing: what is not said at all, what
contradicts itself, which words can mean two things, which cases nobody mentioned, and where the
usual way may not be the owner's. Plain code does the rest:

- **Words that the owner did not write are not theirs.** A question that quotes them is thrown out.
- **A contradiction between two real sentences comes before anything else,** with both sentences.
  It is never folded into another question or taken as answered. If the model's question about it
  can't be used, code asks in its own words and suggests nothing.
- **Each claimed contradiction needs a case:** the model has to name one in which following one
  sentence breaks the other. If it says that there is none, the question is asked like any other
  one, and the page doesn't say that the owner contradicted themselves. Without a clear reply, the
  contradiction stays.
- **What the idea already answers is not asked,** if the model can show the words that answer it.
- **A very vague idea gets only the basic questions.** Details would rest on our guess of what it is
  for. They come in the second batch, when the answers are known.
- **No suggestion goes against the owner's own words in silence.** Each answer is looked at with
  each sentence. If the suggested one gives something up, a better one is looked for, also one that
  nobody thought of. If there is none, the page says what they would lose. For a contradiction we
  always look for a way that keeps as much as possible of both sides.
- **Suggestions that don't fit together are never shown.** One of them is changed. If that doesn't
  help, we take it back and say why. Where an answer changes a later suggestion, the page and the
  prompt show the one that then holds.
- **What is easy to build, or simple for us, is no reason.** A suggestion with no better one is
  taken back.
- **What the tool can't build yet is said at the question,** and where the owner wrote it.
- **A promise in a question is marked:** with the test that would show it, or as not checked.
- **What the program is for comes first, and side issues last.** The model judges that with all
  questions side by side. Side issues and details can be left to us.
- **Amounts are worked out by code** (see `amounts.py`), and what doesn't come out is marked.
- **Nothing is lost in silence.** The page lists what was not asked and why, what was thrown out,
  and what could not be looked for.

The first batch asks at most eight, so that there is room for what the answers bring up (see
`second.py`). What there is no room for is listed with the suggested answer. The owner sees it again
in the charter, marked as a suggestion and not as their words.

What code can't do: notice a gap, a contradiction, a loss, a clash or a promise that the model
does not see, or tell whether a suggestion really is the best one. How well a model does this has
not been measured. See the research plan, "Understand the brief".
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, get_args

from pydantic import Field, ValidationError

from facilitator.planner import able, amounts, keeps
from facilitator.planner import wording as w
from facilitator.planner.idea import (
    Part,
    Quote,
    Statement,
    overlap,
    plain,
    quoted,
    sentences,
    shown,
    sides,
)
from facilitator.planner.keeps import Loss, Lost, weight
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

MOST = 10  # In both batches together.
FIRST = 8  # The most in the first one.
OPTIONS = 4  # The most that a question comes with. One more may be a better way that we look for.
TRIES = 2  # How often a better suggestion is looked for.
TOO_OPEN = 3  # With so many basics open, only those are asked.
SCRIPTED = "scripted"  # The name of a model that is no model: its replies were written by hand.

Kind = Literal["contradiction", "clash", "opened", "gap", "vague", "missing", "habit"]
HEADING: dict[Kind, str] = {
    "contradiction": "You wrote two things that can't both hold",
    "clash": "Two of these don't fit together",
    "opened": "Your answer raises this",
    "gap": "Nothing says what happens here",
    "vague": "This can mean more than one thing",
    "missing": "Not said yet",
    "habit": "Usually done one way. Is it your way?",
}
SETTLES = ("contradiction", "clash")  # Nobody but the owner can answer these.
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


class Instead(Part):
    """What is suggested if an earlier question got one of these answers."""

    question: str
    options: tuple[int, ...] = Field(min_length=1)
    suggested: int
    reason: str
    simpler: int | None = None


class Promise(Part):
    """Something that an option or its reason says will be so. Without a test it is unchecked."""

    option: int
    words: str
    line: str  # The same as a sentence that can stand alone.
    test: str = ""


class Beyond(Part):
    """What the tool can't build yet: an answer, by its number, or a sentence, by its place."""

    what: str
    needs: str


class Question(Part):
    id: str = ""
    kind: Kind
    text: str
    options: tuple[str, ...] = Field(min_length=2, max_length=OPTIONS + 1)
    suggested: int | None  # Counted from 1. None: only the owner can know, or it was taken back.
    reason: str = Field(min_length=1)
    simpler: int | None = None  # Set if the suggestion is much more work than this option.
    matters: Matters
    detail: bool = False
    about: tuple[Quote, ...] = ()
    basic: str = ""  # Which of BASICS it asks for, if it does.
    # The model first called it a contradiction, and then found no case. Now it is like any other.
    doubted: bool = False
    only_if: Condition | None = None
    instead: tuple[Instead, ...] = ()
    promises: tuple[Promise, ...] = ()
    beyond: tuple[Beyond, ...] = ()
    losses: tuple[Loss, ...] = ()  # What each answer gives up of what the owner wrote.
    wrong: tuple[str, ...] = ()  # Numbers in it that don't come out.


class NotAsked(Part):
    text: str
    why: str


class Unfit(Part):
    """Suggestions that don't fit together and that the owner sees already. They are told."""

    questions: tuple[str, ...]
    why: str


class Batch(Part):
    """Everything that came of looking once at what the owner said."""

    model: str
    said: tuple[Statement, ...]  # All that was known before this batch.
    second: bool = False
    questions: tuple[Question, ...] = Field(max_length=MOST)
    later: tuple[Question, ...] = ()  # There was no room for these. The suggestion is used.
    waiting: tuple[Question, ...] = ()  # No room either, but only the owner can answer them.
    unfit: tuple[Unfit, ...] = ()
    answered: tuple[NotAsked, ...] = ()  # The idea says it already, in the words given.
    folded: tuple[NotAsked, ...] = ()  # The same decision as another question, which is named.
    too_early: tuple[str, ...] = ()  # Not looked for yet, because the idea is still too open.
    thrown_out: tuple[NotAsked, ...] = ()
    # Claimed to contradict each other, without a case and without an ordinary question.
    no_case: tuple[tuple[Quote, ...], ...] = ()
    still_open: tuple[str, ...] = ()  # Has to be known, and no usable question was found for it.
    not_looked: tuple[str, ...] = ()  # The model gave no usable reply when asked for this.
    beyond: tuple[Beyond, ...] = ()  # What the owner wrote that the tool can't build yet.
    # What we still have to look for. The questions so far can be answered already: they stay as
    # they are, and more can only come after them.
    more: tuple[Kind, ...] = ()


# --- What code makes of the replies. ---


def _text(row: Any) -> str:
    said = shown(str(row.get("question", ""))) if isinstance(row, dict) else ""
    return said[:300] or "(no text)"


def _long(text: str, most: int) -> bool:
    return len(text.split()) > most


_PLACE = re.compile(
    r"\b(?:first|second|third|fourth|last) (?:option|answer|choice|one)\b"
    r"|\b(?:option|answer|choice) (?:[1-4]|[a-d])\b",
    re.IGNORECASE,
)
_EASY = re.compile(
    r"\b(?:to|and) (?:build|program|code|implement|develop)\b|\bless work\b|\bleast work\b",
    re.IGNORECASE,
)
# "Simpler" is only a reason if it says for whom, or to do what. A "simple list" is another thing.
_SIMPLE = re.compile(
    r"\b(?:simpl(?:e|er|est|icity)|eas(?:y|ier|iest)|straightforward|minimal|lightweight)\b"
    r"(?P<rest>[^.;!?]*)",
    re.IGNORECASE,
)
_OURS = r"(?:logic|code|program|software|tool|app|system|design|approach|solution|data|build\w*)"
_FOR_THEM = re.compile(
    r"\bto (?!build|program|code|implement|develop|maintain|test)\w+"
    r"|\bfor (?:you|your|them|him|her|people|every|any|some|the (?!\w* ?" + _OURS + r"\b))",
    re.IGNORECASE,
)
_NO_NOUN = re.compile(
    rf"^\W*(?:$|(?:and|or|but|for|while|because|since|as|than|when|if|by|with|enough|here|now)\b"
    rf"|(?:\w+ )?{_OURS}\b)",
    re.IGNORECASE,
)
# Words of a promise. A sentence with one of them is a promise until the model says it is none.
_STRONG = re.compile(
    r"\b(?:nobody|no one|never|nothing|always|impossible|guarantee\w*|safe|secure\w*|private"
    r"|locked|encrypted|any computer|can(?:no|')t be)\b",
    re.IGNORECASE,
)
# Whoever asks an ordinary question must not say that the owner contradicted themselves.
_CLAIMS = re.compile(
    r"\b(?:contradict\w*|conflict\w*|inconsisten\w*|incompatib\w*|mutually exclusive"
    r"|can(?:no|')t both|can not both|don't fit together|clash\w*)\b",
    re.IGNORECASE,
)
_OTHER = {"other", "somethingelse", "noneofthese", "noneoftheabove", "idontknow"}


def _bad_reason(reason: str) -> str:
    if not reason:
        return "it gives no reason"
    if _long(reason, 55):
        return "it is too long to be read easily"
    if _PLACE.search(reason):
        return "its reason names an option by its place, and the order has changed"
    if _EASY.search(reason):
        return EASY
    for one in _SIMPLE.finditer(reason):
        if not _FOR_THEM.search(one["rest"]) and _NO_NOUN.search(one["rest"]):
            return EASY
    return ""


EASY = "its reason is how simple or easy it is to build, and not what it does for you"
NO_REASON = (
    "The only reason that we found for one of them was that it is simpler, and that is none."
)


def _mixed(options: list[str]) -> list[str]:
    """In an order that says nothing. A model puts its favourite first, and an owner who sees "We
    suggest a" ten times soon types it without reading."""
    return sorted(options, key=lambda one: hashlib.sha256(one.encode()).digest())


def _sides(about: Sequence[Quote]) -> bool:
    """Are there two that are not the same words?"""
    return any(not overlap(a, b) for i, a in enumerate(about) for b in about[i + 1 :])


@dataclass
class _Found:
    """A question on its way to the owner. `after` is the one whose answer it depends on."""

    question: Question
    after: _Found | None = None
    when: tuple[int, ...] = ()
    into: _Found | None = None  # The one that it was folded into.
    small: bool = False  # The model calls it a detail. Only looked at if it is no contradiction.
    rank: str = ""  # What its answer decides, next to all the others. One of `w.RANKS`.
    tried: int = 0  # How often a better suggestion was looked for.
    # What each answer gives up, by its text. An answer that is missing here was not looked at.
    lost: dict[str, list[Lost]] = field(default_factory=dict)
    shown: bool = False  # The owner may be answering it now, so nothing in it changes any more.
    instead: list[tuple[_Found, tuple[int, ...], int, str, int | None]] = field(
        default_factory=list
    )


@dataclass
class Looking:
    """One batch in the making."""

    ask: Ask
    said: tuple[Statement, ...]
    seed: int = 0
    left_open: tuple[str, ...] = ()  # Questions that the owner wants to decide later.
    # The sources that a question about a contradiction or a clash has already settled.
    decided: tuple[frozenset[str], ...] = ()
    found: list[_Found] = field(default_factory=list)
    unfit: list[tuple[tuple[_Found, ...], str]] = field(default_factory=list)
    answered: list[NotAsked] = field(default_factory=list)
    folded: list[tuple[str, _Found]] = field(default_factory=list)
    thrown_out: list[NotAsked] = field(default_factory=list)
    no_case: list[tuple[Quote, ...]] = field(default_factory=list)
    still_open: list[str] = field(default_factory=list)
    not_looked: list[str] = field(default_factory=list)
    beyond: tuple[Beyond, ...] | None = None  # Of the owner's own words. None: not looked at yet.

    def carry_over(self, waiting: Sequence[Question]) -> None:
        """Contradictions that the batch before had no room for."""
        self.found += [_Found(one) for one in waiting]

    def go_on(self, first: Batch) -> None:
        """Goes on where a batch stopped that the owner already sees."""
        rest = (*first.later, *first.waiting)
        # What nobody has seen yet is checked once more, together with what is still found.
        new: dict[str, object] = {"only_if": None, "instead": (), "promises": (), "beyond": ()}
        by = {one.id: _Found(one, shown=True) for one in first.questions}
        by |= {one.id: _Found(one.model_copy(update=new)) for one in rest}
        for one in rest:
            if one.only_if:
                by[one.id].after, by[one.id].when = by[one.only_if.question], one.only_if.options
            by[one.id].instead = [
                (by[row.question], row.options, row.suggested, row.reason, row.simpler)
                for row in one.instead
            ]
        self.found = list(by.values())
        self.unfit = [(tuple(by[id] for id in one.questions), one.why) for one in first.unfit]
        gone = _Found(_NOBODYS)  # Folded into a question that was then taken as answered.
        self.folded = [(one.text, by.get(one.why, gone)) for one in first.folded]
        self.answered, self.thrown_out = list(first.answered), list(first.thrown_out)
        self.still_open, self.not_looked = list(first.still_open), list(first.not_looked)
        self.beyond, self.no_case = first.beyond, list(first.no_case)

    def new(self) -> list[_Found]:
        return [one for one in self.found if not one.shown]

    async def rows(self, template: str, form: dict[str, Any], **more: str) -> dict[str, list[Any]]:
        """Every list that was asked for, or NoAnswer."""
        reply = await self.ask(self.prompt(template, **more), form, self.seed)
        return {key: rows_of(reply, key) for key in form["required"]}

    def prompt(self, template: str, **more: str) -> str:
        return template.format(
            said=numbered(self.said),
            open=opened(self.left_open),
            known=self.known() or "(none yet)",
            **more,
        )

    def known(self, suggested: bool = False) -> str:
        return "\n".join(
            f"{n}. {one.question.text} "
            + " ".join(f"({m}) {option}" for m, option in enumerate(one.question.options, 1))
            + (self._told(one) if suggested else "")
            for n, one in enumerate(self.found, 1)
        )

    def _told(self, one: _Found) -> str:
        if (pick := one.question.suggested) is None:
            return " We suggest nothing here."
        gone = keeps.told(one.lost.get(one.question.options[pick - 1], ()), self.said)
        return f" We suggest ({pick}), because: {one.question.reason}" + (
            f" [This {gone}]" if gone else ""
        )

    # --- Looking for questions. ---

    async def basics(self) -> list[str]:
        """What the idea has to say and does not. Code decides that, by the words shown."""
        listed = "\n".join(f"- {name}: {what}" for name, what in BASICS.items())
        name = {"type": "string", "enum": list(BASICS)}
        form = w.rows("basics", basics=w.row({"name": name, "number": w.NUMBER, "words": w.TEXT}))
        try:
            rows = (await self.rows(w.BASICS, form, basics=listed))["basics"]
        except NoAnswer:
            self.not_looked.append("what every idea has to say")
            return []
        said = {str(row["name"]) for row in rows if quoted(row, self.said) and "name" in row}
        return [name for name in BASICS if name not in said]

    async def ask_open(self, names: list[str]) -> None:
        """One question about each. The form has one place for each name, so that no other question
        can come under it: these come first, and are not compared with what the owner said."""
        listed = "\n".join(f"- {name}: {BASICS[name]}" for name in names)
        form = {"title": "open", **w.row({name: w.QUESTION for name in names})}
        try:
            reply = await self.ask(self.prompt(w.OPEN, basics=listed), form, self.seed)
        except NoAnswer:
            reply = {}
        given = [name for name in names if isinstance(reply.get(name), dict)]
        await self.take([reply[name] for name in given], "missing", given)
        asked = {one.question.basic for one in self.found}
        self.still_open += [BASICS[name] for name in names if name not in asked]

    async def ask_cases(self, cases: Sequence[str]) -> None:
        """One question about each case that the lines of the charter leave open."""
        if not cases:
            return
        question = w.QUESTION | {
            "properties": {"case": w.NUMBER, **w.QUESTION["properties"]},
            "required": ["case", *w.QUESTION["required"]],
        }
        listed = "\n".join(f"Case {n}: {one}" for n, one in enumerate(cases, 1))
        try:
            rows = (await self.rows(w.CASES, w.rows("cases", questions=question), cases=listed))[
                "questions"
            ]
        except NoAnswer:
            rows = []
        by: dict[int, Any] = {}
        for row in rows:
            number = row.get("case") if isinstance(row, dict) else None
            if isinstance(number, int) and 1 <= number <= len(cases):
                by.setdefault(number, row)
        for number, case in enumerate(cases, 1):
            before = len(self.found)
            if number in by:
                await self.take([by[number]], "gap", [""])
            if len(self.found) == before:
                self.still_open.append(case)

    async def look(self, kind: Kind) -> None:
        what, task = w.LOOK[kind]
        try:
            form = w.rows(kind, questions=w.QUESTION)
            rows = (await self.rows(w.START + "{task}" + w.FORM, form, task=task))["questions"]
        except NoAnswer:
            self.not_looked.append(what)
            return
        await self.take(rows, kind, [""] * len(rows))

    async def prove(self) -> None:
        """Every contradiction that was claimed needs a case.

        It is only taken back if the model says that there is no case, or names none. If the reply
        is missing or broken in any other way, it stays: losing a real one would be worse.

        What is taken back is often a good question under a wrong name, so it is asked like any
        other one. If its own words still speak of a contradiction, it is only listed.
        """
        claimed = [one for one in self.found if one.question.kind == "contradiction"]
        if not claimed:
            return
        listed = "\n".join(
            f"Pair {n}: " + " / ".join(f'"{quote.words}"' for quote in one.question.about)
            for n, one in enumerate(claimed, 1)
        )
        try:
            rows = (await self.rows(w.PROOF, w.rows("proof", pairs=w.PROOFS), pairs=listed))[
                "pairs"
            ]
        except NoAnswer:
            return
        for n, one in enumerate(claimed, 1):
            mine = [row for row in rows if isinstance(row, dict) and row.get("pair") == n]
            if not mine or not all(_no_case(row) for row in mine):
                continue
            asked = one.question
            words = " ".join((asked.text, asked.reason, *asked.options))
            if asked.suggested is None or _CLAIMS.search(words):
                self.no_case.append(asked.about)
                self.found.remove(one)
            else:
                one.question = asked.model_copy(
                    update={"kind": "missing", "doubted": True, "detail": one.small}
                )

    async def take(self, rows: list[Any], kind: Kind, basics: list[str]) -> None:
        """Keep what can be asked. What can't is asked for once more, with the fault named."""
        rows = list(rows)
        made = [self.made(row, kind, name) for row, name in zip(rows, basics, strict=True)]
        broken = [n for n, one in enumerate(made) if isinstance(one, str)]
        if broken:
            again = await self.mend([(rows[n], str(made[n])) for n in broken], kind)
            # With one missing, nobody can say which belongs to which.
            for n, row in zip(broken, again, strict=True) if len(again) == len(broken) else ():
                better = self.made(row, kind, basics[n])
                if isinstance(better, Question) or better == EASY:
                    made[n], rows[n] = better, row
        for n, one in enumerate(made):
            if one == EASY:  # The question is still a good one. Only nothing speaks for our answer.
                made[n] = self.made(rows[n], kind, basics[n], reasoned=False)
        kept = list[_Found]()
        for n, one in enumerate(made):
            if isinstance(one, str) and kind in SETTLES:
                one = self.in_our_words(rows[n], kind) or one
            if isinstance(one, str):
                self.thrown_out.append(NotAsked(text=_text(rows[n]), why=one))
                continue
            small = rows[n].get("detail") is True and one.matters != "useless"
            kept.append(_Found(one, small=small))
            condition = None if kind in SETTLES else _condition(rows[n], self.found)
            if condition:
                kept[-1].after, kept[-1].when = condition
        self.found += kept

    async def mend(self, broken: list[tuple[Any, str]], kind: Kind) -> list[Any]:
        listed = "\n\n".join(
            f"{n}. {json.dumps(row, ensure_ascii=False)}\nThe fault: {why}."
            for n, (row, why) in enumerate(broken, 1)
        )
        try:
            form = w.rows(f"mend {kind}", questions=w.QUESTION)
            return (await self.rows(w.MEND, form, broken=listed))["questions"]
        except NoAnswer:
            return []

    def made(self, raw: Any, kind: Kind, basic: str = "", reasoned: bool = True) -> Question | str:
        """A question that can be asked, or what is wrong with it. If it is not `reasoned`, nothing
        is suggested."""
        if not isinstance(raw, dict):
            return "it is not in the form that was asked for"
        listed = raw.get("options")
        offered = [shown(str(one)) for one in listed] if isinstance(listed, list) else []
        pick, simpler = raw.get("suggested"), raw.get("simpler")
        if not isinstance(pick, int) or not 1 <= pick <= len(offered):
            return "the suggested answer is none of the options"
        if len(offered) > OPTIONS:
            return "it does not have 2 to 4 options"
        best = offered[pick - 1]
        options = _mixed([one for one in offered if plain(one) not in _OTHER])
        if best not in options:
            return 'the suggested answer is no answer, but only "other"'
        if len({plain(one) for one in options}) < len(options):
            return "two of its options are the same"
        raw_about = raw.get("about") or []
        if not isinstance(raw_about, list):
            return "it is not in the form that was asked for"
        about = [quoted(one, self.said) for one in raw_about]
        if None in about:
            words = _words(raw_about[about.index(None)])
            return f'it quotes words that are not in that place: "{words}"'
        reason, matters = shown(str(raw.get("reason", ""))), raw.get("matters")
        try:
            made = Question(
                kind=kind,
                text=shown(str(raw.get("question", ""))),
                options=tuple(options),
                suggested=options.index(best) + 1,
                reason=reason,
                simpler=_other(simpler, offered, options, best),
                matters=matters,  # type: ignore[arg-type]
                detail=raw.get("detail") is True
                and matters != "useless"
                and not basic
                and kind not in (*SETTLES, "opened", "gap"),
                about=tuple(one for one in about if one),
                basic=basic,
            )
        except ValidationError:
            return "it is not in the form that was asked for, or does not have 2 to 4 options"
        fault = _bad_reason(reason)
        if fault == EASY and not reasoned:
            made = made.model_copy(update=_taken_back(NO_REASON))
        elif fault:
            return fault
        if not about and not basic:
            return "it does not say which words it is about"
        if made.text.count("?") != 1 or not made.text.endswith("?"):
            return "it is not one single question"
        if _long(made.text, 40) or any(_long(one, 35) for one in options):
            return "it is too long to be read easily"
        if plain(reason) in {plain(one) for one in (*options, made.text)}:
            return "its reason only repeats the answer or the question"
        return self.fault(made) or made

    def fault(self, one: Question) -> str:
        """What only holds for some kinds of question."""
        by = {said.source: said for said in self.said}
        answers = any(by[quote.source].asked for quote in one.about)
        if one.kind in SETTLES:
            # What an answer has replaced no longer counts, so nothing can clash with it.
            live = [quote for quote in one.about if not by[quote.source].replaced_by]
            if not _sides(live):
                return "it does not quote two sides that both still hold"
            if any({quote.source for quote in live} <= pair for pair in self.decided):
                return "an answer of yours has already settled it"
        if one.kind in ("clash", "opened") and not answers:
            return "it is not about an answer"
        if one.kind == "opened" and one.matters == "comfort":
            return "it is not important enough to ask again"
        return ""

    def in_our_words(self, raw: Any, kind: Kind) -> Question | None:
        """For two sides that are really the owner's, when the question about them can't be used."""
        listed = raw.get("about") if isinstance(raw, dict) else None
        about: list[Quote] = []
        for one in listed if isinstance(listed, list) else ():
            quote = quoted(one, self.said)
            if quote and not any(overlap(quote, old) for old in about):
                about.append(quote)
        about = about[:4]
        if len(about) < 2:
            return None
        by, places = {one.source: one.words for one in self.said}, [one.source for one in about]
        made = Question(
            kind=kind,
            text="Which of these counts for you?",
            options=tuple(
                f'"{by[one.source] if places.count(one.source) == 1 else one.words}"'
                for one in about
            ),
            suggested=None,
            reason="Both come from you, and we found nothing else that settles it.",
            matters="useless",
            about=tuple(about),
        )
        return None if self.fault(made) else made

    # --- Looking at all of them together. ---

    async def fold(self) -> None:
        """Questions for the same decision become one: the one that matters most."""
        groups: list[list[int]] = []
        texts: dict[str, int] = {}
        for n, one in enumerate(self.found):
            key = plain(one.question.text) + "|".join(sorted(map(plain, one.question.options)))
            first = texts.setdefault(key, n)
            if first != n:
                groups.append([first, n])
        if len(self.found) > 1:
            try:
                rows = (await self.rows(w.SAME, w.rows("same", groups=w.NUMBERS)))["groups"]
            except NoAnswer:
                rows = []  # The owner sees the repeats instead.
            groups += [_numbers(row) for row in rows]
        for group in groups:
            some = [self.found[n] for n in sorted(set(group)) if 0 <= n < len(self.found)]
            some = [one for one in some if one.into is None]
            # A contradiction is never folded away: each one needs both of its sides seen.
            others = [one for one in some if one.question.kind not in SETTLES and not one.shown]
            if len(some) < 2 or not others:
                continue
            best = min(some, key=lambda one: (not one.shown, _weight(one)))
            if best.shown and best.question.only_if:
                continue  # It may never be asked, and what the owner sees can't be changed.
            for one in others:
                if one.question.basic and best.question.basic:
                    continue  # Two different things that every idea has to say, whoever denies it.
                if one is not best:
                    one.into = best
                    if (one.after, one.when) != (best.after, best.when):
                        best.after, best.when = None, ()  # One of them is needed in any case.
                    if not one.question.detail:
                        best.question = best.question.model_copy(update={"detail": False})
                    self.folded.append((one.question.text, best))
        self.found = [one for one in self.found if one.into is None]

    async def drop_answered(self) -> None:
        """Do not ask what the owner already said. The words have to be real, and new."""
        asked = [
            one for one in self.new() if one.question.kind not in SETTLES and not one.question.basic
        ]
        if not asked:
            return
        # No number stands for a sentence and for a question. When both began with 1, the model
        # often took a question and a sentence for a pair only because they had the same number.
        before = len(self.said)
        listed = "\n".join(f"{n}. {one.question.text}" for n, one in enumerate(asked, before + 1))
        form = w.rows(
            "said", answers=w.row({"question": w.NUMBER, "number": w.NUMBER, "words": w.TEXT})
        )
        try:
            rows = (await self.rows(w.ANSWERED, form, listed=listed))["answers"]
        except NoAnswer:
            self.not_looked.append("questions that you have already answered")
            return
        for row in rows:
            quote = quoted(row, self.said)
            number = row.get("question")
            one = _pick(number - before, asked) if quote and isinstance(number, int) else None
            if quote is None or one is None or one not in self.found:
                continue
            if quote.without:
                continue  # Perhaps it was read the wrong way round. Asking does no harm.
            if any(overlap(quote, old) for old in one.question.about):
                continue  # The words that raised the question do not answer it.
            self.found.remove(one)
            self.answered.append(NotAsked(text=one.question.text, why=sides((quote,), self.said)))

    # --- Making the suggestions good ones. ---

    async def settle(self) -> None:
        """No suggestion goes against what the owner wrote or against another one, or it says so."""
        for one in self.new():
            await self.against(one, one.question.options)
        await self.between()
        clashes = await self.fit()
        if clashes:  # A better suggestion may have settled it, and a claim needs a second look.
            clashes = await self.fit(again=True)
        for _ in range(TRIES):
            faults = self.faults(clashes)
            better = [await self.another(one, why, clash) for one, why, clash in faults]
            if not any(better):
                break
            clashes = await self.fit(again=True)
        self.take_back(clashes)
        for one in self.new():
            losses = keeps.by_option(one.question.options, one.lost)
            one.question = one.question.model_copy(update={"losses": losses})

    async def against(self, one: _Found, answers: Sequence[str]) -> None:
        """What each of these answers gives up, looked at with every sentence of the owner's."""
        some, told = (
            keeps.places(self.said),
            "\n".join(f"{n}. {text}" for n, text in enumerate(answers, 1)),
        )
        found: list[list[Lost]] = [[] for _ in answers]
        for start in range(0, len(some), keeps.AT_ONCE):
            places = some[start : start + keeps.AT_ONCE]
            prompt = self.prompt(w.AGAINST, question=one.question.text, listed=told)
            try:
                reply = await self.ask(prompt, keeps.form(len(answers), places), self.seed)
            except NoAnswer:
                reply = {}
            for n in range(len(answers)):
                lost = keeps.lost_of(reply.get(str(n + 1)), self.said, places)
                if lost is None:
                    self.not_looked.append(f'what the answers to "{one.question.text}" give up')
                    return
                found[n] += lost
        one.lost |= dict(zip(answers, found, strict=True))

    def weighs(self, one: _Found, option: int | None) -> keeps.Weight | None:
        """How much an answer gives up. With no answer: the least of all. None: nobody knows."""
        texts = one.question.options if option is None else [one.question.options[option - 1]]
        known = [weight(one.lost[text]) for text in texts if text in one.lost]
        return min(known) if len(known) == len(texts) else None

    async def between(self) -> None:
        """For each contradiction, a way that keeps as much as possible of both sides."""
        some = [one for one in self.new() if _settles(one) and one.question.about]
        if not some:
            return
        listed = "\n".join(
            f"Pair {n}: " + " / ".join(f'"{quote.words}"' for quote in one.question.about)
            for n, one in enumerate(some, 1)
        )
        try:
            form = w.rows("between", **w.BETWEEN_FORM)
            rows = (await self.rows(w.BETWEEN, form, pairs=listed))["pairs"]
        except NoAnswer:
            self.not_looked.append("a way that keeps something of both sides")
            return
        for row in rows:
            one = _pick(row.get("pair"), some) if isinstance(row, dict) else None
            if one and not one.tried and row.get("found") is not False:
                one.tried += 1
                await self.adopt(one, str(row.get("way", "")), row.get("reason"))

    def faults(
        self, clashes: Sequence[tuple[tuple[_Found, ...], str]]
    ) -> list[tuple[_Found, str, bool]]:
        """Which suggestions have to change, why, and if it is because of another suggestion."""
        why: dict[int, list[str]] = {}
        clashing = {id(one) for some, _ in clashes if (one := _to_change(some))}
        for some, reason in clashes:
            if one := _to_change(some):
                others = " / ".join(
                    f'"{two.question.options[two.question.suggested - 1]}"'
                    for two in some
                    if two is not one and two.question.suggested
                )
                why.setdefault(id(one), []).append(
                    f"It does not fit with what we suggest elsewhere: {others} {reason}"
                )
        for one in self.new():
            pick = one.question.suggested
            if pick and (lost := one.lost.get(one.question.options[pick - 1])):
                why.setdefault(id(one), []).append(f"It {keeps.told(lost, self.said)}.")
        return [
            (one, "\n".join(f"- {text}" for text in why[id(one)]), id(one) in clashing)
            for one in self.found
            if id(one) in why and one.tried < TRIES
        ]

    async def another(self, one: _Found, faults: str, clash: bool) -> bool:
        """Looks for a better suggestion, and says if there is one."""
        one.tried += 1
        asked = one.question
        gone = [keeps.told(one.lost.get(text, ()), self.said) for text in asked.options]
        listed = "\n".join(
            f"{n}. {text}" + (f" [{lost}]" if lost else "")
            for n, (text, lost) in enumerate(zip(asked.options, gone, strict=True), 1)
        )
        others = "\n".join(
            f'- {two.question.text} "{two.question.options[two.question.suggested - 1]}"'
            for two in self.found
            if two is not one and two.question.suggested
        )
        if others:
            others = f"\nIt also has to fit with what we suggest elsewhere:\n{others}\n"
        prompt = self.prompt(
            w.ANOTHER, question=asked.text, listed=listed, pick=str(asked.suggested),
            faults=faults, others=others,
        )  # fmt: skip
        try:
            reply = await self.ask(prompt, w.ANOTHER_FORM, self.seed + one.tried)
        except NoAnswer:
            return False
        pick, text = reply.get("suggested"), str(reply.get("new", ""))
        if isinstance(pick, int) and 1 <= pick <= len(asked.options):
            text = asked.options[pick - 1]
        return await self.adopt(one, text, reply.get("reason"), clash)

    async def adopt(self, one: _Found, text: str, why: Any, clash: bool = False) -> bool:
        """Takes this answer as the suggestion, if it gives up less than the one so far. One that
        clashes is also changed for one that gives up just as much."""
        asked, text, reason = one.question, shown(text), shown(str(why or ""))
        same = [old for old in asked.options if plain(old) == plain(text)]
        text = same[0] if same else text
        now = asked.suggested and asked.options[asked.suggested - 1]
        room = same or len(asked.options) <= OPTIONS
        if not plain(text) or plain(text) in _OTHER or _long(text, 35) or text == now or not room:
            return False
        if _bad_reason(reason):
            return False
        if text not in one.lost:
            await self.against(one, [text])
        before = self.weighs(one, asked.suggested)
        if text not in one.lost or before is None:
            return False
        new = weight(one.lost[text])
        if not (new < before or (clash and new == before)):
            return False
        if not same:
            self.add(one, text)
        pick = one.question.options.index(text) + 1
        one.question = one.question.model_copy(
            update={"suggested": pick, "reason": reason, "simpler": None}
        )
        one.instead = [row for row in one.instead if row[2] != pick]
        return True

    def add(self, one: _Found, text: str) -> None:
        """One more answer, somewhere among the others. Every number that changes is changed."""
        old = one.question.options
        options = _mixed([*old, text])
        at = {n: options.index(this) + 1 for n, this in enumerate(old, 1)}
        one.question = one.question.model_copy(
            update={
                "options": tuple(options),
                "suggested": at.get(one.question.suggested or 0),
                "simpler": at.get(one.question.simpler or 0),
            }
        )
        one.instead = [
            (before, when, at[pick], reason, at.get(simpler or 0))
            for before, when, pick, reason, simpler in one.instead
        ]
        for other in self.found:
            if other.after is one:
                other.when = tuple(sorted(at[n] for n in other.when))
            other.instead = [
                (this, tuple(sorted(at[n] for n in when)), pick, reason, simpler)
                if this is one
                else (this, when, pick, reason, simpler)
                for this, when, pick, reason, simpler in other.instead
            ]

    def take_back(self, clashes: Sequence[tuple[tuple[_Found, ...], str]]) -> None:
        """What still doesn't fit is no suggestion of ours. Only what the owner already sees stays
        as it is, and then they are told."""
        for some, why in clashes:
            suggesting = [one for one in some if one.question.suggested]
            if len(suggesting) < 2:
                continue  # One of them was taken back already.
            if one := _to_change(some):
                other = next(two for two in suggesting if two is not one)
                one.question = one.question.model_copy(
                    update=_taken_back(
                        f"What we had in mind doesn't fit with our suggestion for \""
                        f'{other.question.text}" {why}'
                    )
                )
                one.instead = []
            else:
                self.unfit.append((some, why))

    async def rank(self) -> None:
        """What the program is for comes first, and side issues last. The model judges that with
        all of them side by side: one at a time, everything seems to matter."""
        if all(one.rank for one in self.new()):
            return
        listed = "\n".join(f"{n}. {one.question.text}" for n, one in enumerate(self.found, 1))
        try:
            reply = await self.ask(self.prompt(w.ORDER, listed=listed), w.ORDER_FORM, self.seed)
            rows = rows_of(reply, "questions")
        except NoAnswer:
            self.not_looked.append("which questions matter most")
            rows = []
        for row in rows:
            one = _pick(row.get("number"), self.found) if isinstance(row, dict) else None
            if one and not one.shown and row.get("decides") in w.RANKS:
                one.rank = row["decides"]
        for one in self.new():
            one.rank = one.rank or "part"
            asked = one.question
            always = _settles(one) or asked.basic or asked.kind in ("opened", "gap")
            if one.rank == "side" and not always:
                one.question = asked.model_copy(update={"detail": True})

    async def amounts(self) -> None:
        """Works out the numbers in the answers, the reasons and the tests."""
        new = self.new()
        groups = [
            amounts.Group(
                [*asked.options, asked.reason, *(two.test for two in asked.promises)],
                context=" ".join(quote.words for quote in asked.about),
            )
            for asked in (one.question for one in new)
        ]
        # The options of a contradiction may be the owner's own words.
        some = [n for n, one in enumerate(new) if one.question.suggested is not None]
        if not await amounts.check([groups[n] for n in some], self.ask, self.seed):
            self.not_looked.append("amounts that don't come out")
        for n in some:
            asked, texts = new[n].question, groups[n].texts
            many = len(asked.options)
            tests = zip(asked.promises, texts[many + 1 :], strict=True)
            new[n].question = asked.model_copy(
                update={
                    "options": tuple(texts[:many]),
                    "reason": texts[many],
                    "promises": tuple(two.model_copy(update={"test": test}) for two, test in tests),
                    "wrong": tuple(groups[n].wrong),
                }
            )

    async def fit(self, again: bool = False) -> list[tuple[tuple[_Found, ...], str]]:
        """Looks at the suggestions as one set, and gives what doesn't fit together. The first time
        it also takes better ones, and those that follow from an answer."""
        if not any(one.question.suggested is not None for one in self.new()):
            return []
        form = w.rows("fit again" if again else "fit", **w.FIT_FORM)
        try:
            reply = await self.rows(w.FIT, form, suggested=self.known(suggested=True))
        except NoAnswer:
            self.not_looked.append("suggestions that don't fit together")
            return []
        clashes = self.clashes(reply["clashes"])
        if not again:
            self.better(reply["better"])
            self.other_way(reply["instead"])
        return clashes

    def clashes(self, rows: list[Any]) -> list[tuple[tuple[_Found, ...], str]]:
        found = []
        for row in rows:
            some = _numbers(row.get("questions")) if isinstance(row, dict) else []
            clash = tuple(self.found[n] for n in dict.fromkeys(some) if 0 <= n < len(self.found))
            if len([one for one in clash if one.question.suggested]) > 1:
                found.append((clash, shown(str(row.get("why", "")))))
        return found

    def better(self, rows: list[Any]) -> None:
        for row in rows:
            one = _pick(row.get("question"), self.found) if isinstance(row, dict) else None
            if (
                one
                and not one.shown
                and one.question.suggested
                and (new := _suggestion(row, one.question))
            ):
                pick, reason, simpler = new
                then, now = self.weighs(one, pick), self.weighs(one, one.question.suggested)
                if then and now and then > now:
                    continue  # It would give up more of what they wrote.
                one.question = one.question.model_copy(
                    update={"suggested": pick, "reason": reason, "simpler": simpler}
                )

    def other_way(self, rows: list[Any]) -> None:
        for row in rows:
            one = _pick(row.get("question"), self.found) if isinstance(row, dict) else None
            before = _pick(row.get("after"), self.found) if one else None
            if not one or not before or one is before or not one.question.suggested or one.shown:
                continue
            answers = [n + 1 for n in _numbers(row.get("answers"))]
            when = tuple(sorted({n for n in answers if 1 <= n <= len(before.question.options)}))
            new = _suggestion(row, one.question)
            if not when or not new or new[0] == one.question.suggested:
                continue
            then, now = self.weighs(one, new[0]), self.weighs(one, one.question.suggested)
            if not then or not now or then <= now:
                one.instead.append((before, when, *new))

    async def promises(self) -> None:
        """Mark what a question promises. Strong words in a reason are a promise until cleared."""
        listed: list[tuple[_Found, int, str]] = []
        # The promises so far, by their place in the list: as a line of its own, and the test.
        tests: dict[int, tuple[str, str]] = {}
        for one in self.new():
            asked = one.question
            if asked.suggested is None:
                continue  # The options are the owner's own words.
            # What an option says becomes a line of the charter anyway, with an example or a mark.
            listed += [(one, n, option) for n, option in enumerate(asked.options, 1)]
            for pick, reason in (
                (asked.suggested, asked.reason),
                *((pick, reason) for _, _, pick, reason, _ in one.instead),
            ):
                for part in sentences(reason):
                    if _STRONG.search(part.words):
                        tests[len(listed)] = (part.words, "")
                    listed.append((one, pick, part.words))
        if not listed:
            return
        text = "\n".join(
            f"{n + 1}. {'* ' if n in tests else ''}{words}"
            for n, (_, _, words) in enumerate(listed)
        )
        try:
            form = w.rows("promises", **w.PROMISES_FORM)
            rows = (await self.rows(w.PROMISES, form, listed=text))["sentences"]
        except NoAnswer:
            self.not_looked.append("promises that would need a check")
            rows = []
        for row in rows:
            number = row.get("number") if isinstance(row, dict) else None
            if not isinstance(number, int) or not 1 <= number <= len(listed):
                continue
            if row.get("promise") is True:
                line = shown(str(row.get("line", ""))) or listed[number - 1][2]
                tests[number - 1] = (line, shown(str(row.get("test", ""))))
            elif row.get("promise") is False:
                tests.pop(number - 1, None)
        for n in sorted(tests):
            one, option, words = listed[n]
            line, test = tests[n]
            made = Promise(option=option, words=words, line=line, test=test)
            one.question = one.question.model_copy(
                update={"promises": (*one.question.promises, made)}
            )

    async def able(self) -> tuple[Beyond, ...]:
        """Mark each answer that the tool can't build yet. Returns the owner's own words of it."""
        answers = [
            (one, n, text) for one in self.new() for n, text in enumerate(one.question.options, 1)
        ]
        own = [one for one in self.said if one.whose == "words" and self.beyond is None]
        texts = [*(text for _, _, text in answers), *(one.words for one in own)]
        found, replied = await able.beyond(texts, self.ask, self.seed)
        if not replied:
            self.not_looked.append("what the tool can't build yet")
        for place, (one, n, _) in enumerate(answers):
            if place in found:
                made = Beyond(what=str(n), needs=found[place])
                one.question = one.question.model_copy(
                    update={"beyond": (*one.question.beyond, made)}
                )
        for one in self.new():
            asked = one.question
            # Nobody should have to guess what they can have. The suggestion stays the model's.
            if asked.basic == "place" and len(asked.beyond) == len(asked.options) < OPTIONS:
                one.question = asked.model_copy(update={"options": (*asked.options, able.HERE)})
        if self.beyond is None:
            self.beyond = tuple(
                Beyond(what=one.source, needs=found[place])
                for place, one in enumerate(own, len(answers))
                if place in found
            )
        return self.beyond

    async def batch(
        self, model: str, room: int, number: int = 1, letter: str = "S",
        more: tuple[Kind, ...] = (), **rest_of_it: Any,
    ) -> Batch:  # fmt: skip
        """What the owner is asked now: at most `room` questions, the first one called `number`.

        `more` is what we still look for. Until then the details wait: they come last. So does what
        was no contradiction after all: a question that is shown keeps its place, and it must not
        take one from a question that matters more."""
        await self.fold()
        await self.drop_answered()
        await self.rank()
        await self.settle()
        await self.promises()
        await self.amounts()
        beyond = await self.able()
        ordered = _in_order(self.found)
        # What only makes it less pleasant is no reason to ask a second time.
        asked = [one for one in ordered if not _small_gap(one) and not (more and _can_wait(one))][
            :room
        ]
        rest = [one for one in ordered if one not in asked]
        waiting = [one for one in rest if _settles(one)]
        # Without a suggestion, we can take none for them. They are named, and nothing waits.
        none = [one for one in rest if one.question.suggested is None and one not in waiting]
        self.still_open += [one.question.text for one in none]
        ordered = [one for one in ordered if one not in none]
        later = [one for one in rest if one not in waiting and one not in none]
        ids = {id(one): f"Q{n}" for n, one in enumerate(asked, number)}
        ids |= {id(one): f"{letter}{n}" for n, one in enumerate(later, 1)}
        ids |= {id(one): f"W{n}" for n, one in enumerate(waiting, 1)}

        def named(some: Collection[_Found]) -> tuple[Question, ...]:
            return tuple(_named(one, ids, ordered) for one in some)

        return Batch(
            model=model,
            said=self.said,
            questions=named(asked),
            later=named(later),
            waiting=named(waiting),
            unfit=tuple(
                Unfit(questions=tuple(ids[id(one)] for one in some), why=why)
                for some, why in self.unfit
            ),
            answered=tuple(self.answered),
            folded=tuple(NotAsked(text=t, why=_last(into, ids)) for t, into in self.folded),
            thrown_out=tuple(self.thrown_out),
            no_case=tuple(self.no_case),
            still_open=tuple(self.still_open),
            not_looked=tuple(dict.fromkeys(self.not_looked)),
            beyond=beyond,
            more=more,
            **rest_of_it,
        )


def _no_case(row: Mapping[str, Any]) -> bool:
    return row.get("found") is False or ("case" in row and not plain(str(row["case"])))


def numbered(said: Sequence[Statement]) -> str:
    return "\n".join(f"{n}. {one.told()}" for n, one in enumerate(said, 1))


def opened(left_open: Sequence[str]) -> str:
    if not left_open:
        return ""
    listed = "\n".join(f"- {one}" for one in left_open)
    return f"\nThey want to decide these later. Do not ask about them again:\n{listed}\n"


def _words(raw: Any) -> str:
    return shown(str(raw.get("words", "")))[:200] if isinstance(raw, dict) else ""


def _numbers(raw: Any) -> list[int]:
    """Counted from 0, as our own lists are."""
    return [n - 1 for n in raw if isinstance(n, int)] if isinstance(raw, list) else []


def _pick(number: Any, some: Sequence[_Found]) -> _Found | None:
    return some[number - 1] if isinstance(number, int) and 1 <= number <= len(some) else None


def _other(number: Any, offered: list[str], options: list[str], best: str) -> int | None:
    """Where the simpler option went, if it is another one than the suggested."""
    if not isinstance(number, int) or not 1 <= number <= len(offered):
        return None
    other = offered[number - 1]
    return options.index(other) + 1 if other in options and other != best else None


def _suggestion(row: Any, asked: Question) -> tuple[int, str, int | None] | None:
    """A new suggestion for a question that has one, if it can be used."""
    pick, simpler = row.get("suggested"), row.get("simpler")
    reason = shown(str(row.get("reason", "")))
    many = range(1, len(asked.options) + 1)
    if pick not in many or _bad_reason(reason):
        return None
    return pick, reason, simpler if simpler in many and simpler != pick else None


def _condition(row: Any, known: Sequence[_Found]) -> tuple[_Found, tuple[int, ...]] | None:
    """The earlier question that a question depends on. Anything unclear: it is always asked."""
    said = row.get("only_if") if isinstance(row, dict) else None
    if not isinstance(said, dict) or (before := _pick(said.get("question"), known)) is None:
        return None
    many = len(before.question.options)
    when = tuple(sorted({n + 1 for n in _numbers(said.get("options")) if 0 <= n < many}))
    # A condition that every answer meets is none.
    return (before, when) if when and len(when) < many else None


def _small_gap(one: _Found) -> bool:
    return one.question.kind == "gap" and one.question.matters == "comfort"


def _taken_back(why: str) -> dict[str, object]:
    """Nothing is suggested any more. Then nobody can leave the question to us either."""
    return {"suggested": None, "simpler": None, "reason": why}


def _to_change(some: Sequence[_Found]) -> _Found | None:
    """Which of the suggestions that don't fit together has to change: the one that matters least.
    What the owner sees already stays as it is."""
    free = [one for one in some if not one.shown and one.question.suggested]
    return max(free, key=_weight, default=None)


def _can_wait(one: _Found) -> bool:
    return one.question.detail or one.question.doubted


def _settles(one: _Found) -> bool:
    return one.question.kind in SETTLES


def _weight(one: _Found) -> tuple[bool, bool, bool, int, int, bool, bool, int]:
    """The smallest comes first: what changes the plan most."""
    asked = one.question
    return (
        not _settles(one),
        asked.basic != "purpose",
        asked.detail,
        w.RANKS.index(one.rank or "part"),
        WEIGHT.index(asked.matters),
        not asked.basic,
        asked.doubted,
        get_args(Kind).index(asked.kind),
    )


def _in_order(found: Sequence[_Found]) -> list[_Found]:
    """What changes the plan first, and no question before one that it depends on."""
    for one in found:
        # Folded into another question, whose options are not the same ones, or gone: always ask.
        if one.after is not None and one.after not in found:
            one.after, one.when = None, ()
        one.instead = [row for row in one.instead if row[0] in found]

    def before(one: _Found) -> list[_Found]:
        return [*([one.after] if one.after else []), *(row[0] for row in one.instead)]

    # What a weighty question depends on is weighty too.
    todo = [one for one in found if not one.question.detail]
    while todo:
        for parent in before(todo.pop()):
            if parent.question.detail:
                parent.question = parent.question.model_copy(update={"detail": False})
                todo.append(parent)
    # What the owner sees already keeps its place. All of these change the plan.
    ordered = [one for one in found if one.shown]
    # All that change the plan, then the details. No weighty one waits for a detail any more.
    for detail in (False, True):
        waiting = sorted(
            (one for one in found if one.question.detail is detail and not one.shown), key=_weight
        )
        while waiting:
            free = [one for one in waiting if one.after is None or one.after in ordered]
            # Suggestions may depend on each other in a circle. A real condition never does.
            ready = next(
                (one for one in free if all(row[0] in ordered for row in one.instead)), free[0]
            )
            waiting.remove(ready)
            ordered.append(ready)
    return ordered


def _named(one: _Found, ids: Mapping[int, str], ordered: list[_Found]) -> Question:
    if one.shown:
        return one.question
    place = ordered.index(one)
    return one.question.model_copy(
        update={
            "id": ids[id(one)],
            "only_if": one.after and Condition(question=ids[id(one.after)], options=one.when),
            "instead": tuple(
                Instead(
                    question=ids[id(parent)], options=when, suggested=pick, reason=reason,
                    simpler=simpler,
                )
                for parent, when, pick, reason, simpler in one.instead
                if ordered.index(parent) < place
            ),
        }
    )  # fmt: skip


def _last(one: _Found, ids: Mapping[int, str]) -> str:
    """What the owner sees instead of a question that was folded into this one."""
    while one.into is not None:
        one = one.into
    return ids.get(id(one), "")  # Empty if that one was taken as answered.


# What is looked for once the first questions are there.
DETAILS: tuple[Kind, ...] = ("vague", "missing", "habit")
# Stands for a question that is no longer there.
_NOBODYS = Question(
    kind="missing", text="-", options=("-", "."), suggested=None, reason="-", matters="comfort"
)


async def ask_first(text: str, ask: Ask, model: str, seed: int = 0) -> Batch:
    """The first questions about an idea, so that the owner need not wait for all of them.

    Nothing is asked before the sentences were compared with each other: an answer to anything else
    could be worth nothing if two of them can't both hold. `more` names what is still to be done.
    """
    looking = Looking(ask, sentences(text), seed)
    await looking.look("contradiction")
    await looking.prove()
    if names := await looking.basics():
        await looking.ask_open(names)
    # Details of something whose purpose nobody knows yet would be our guess, not the owner's idea.
    vague = "purpose" in names or len(names) >= TOO_OPEN
    if vague:
        early = tuple(w.LOOK[kind][0] for kind in DETAILS)
        return await looking.batch(model, FIRST, too_early=early)
    left = list(DETAILS)
    await looking.rank()
    while left and all(_can_wait(one) for one in looking.found):
        await looking.look(left.pop(0))
        await looking.rank()
    return await looking.batch(model, FIRST, more=tuple(left))


async def ask_more(text: str, first: Batch, ask: Ask, seed: int = 0, rounds: int = 1) -> Batch:
    """The whole batch. It begins with the questions of `first`, exactly as they are.

    In each further round, the model sees what is found already and is asked for what is still
    missing."""
    looking = Looking(ask, sentences(text), seed)
    looking.go_on(first)
    for kind in (*first.more, *DETAILS * (rounds - 1)):
        await looking.look(kind)
    return await looking.batch(first.model, FIRST)


async def ask_about(text: str, ask: Ask, model: str, seed: int = 0) -> Batch:
    """The first batch about an idea, and an account of all that was not asked."""
    first = await ask_first(text, ask, model, seed)
    return await ask_more(text, first, ask, seed) if first.more else first
