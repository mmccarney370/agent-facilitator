"""What the owner sees of the questions, and how their answers are taken.

The page shows the owner's own sentences first, then each question with the words it is about, the
possible answers, one suggestion with its reason, and what still needs checking. What was not asked
comes last, with the reason. Only a letter, the owner's own words, "any" and "later" are an answer.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from textwrap import wrap
from typing import NamedTuple

from facilitator.planner import able, amounts
from facilitator.planner.idea import Statement, left_out, sides
from facilitator.planner.questions import FIRST, HEADING, SCRIPTED, Batch, Question
from facilitator.planner.talk import (
    LEAVE,
    LETTERS,
    OURS,
    Best,
    How,
    Said,
    applies,
    leaves_details,
    suggestion,
    taken,
    understood,
)  # fmt: skip
from facilitator.planner.wording import LOOK

WIDTH = 92


def lines_of(text: str, first: str = "", then: str | None = None) -> list[str]:
    after = " " * len(first) if then is None else then
    return wrap(
        text, WIDTH, initial_indent=first, subsequent_indent=after, break_on_hyphens=False
    ) or [first.rstrip()]


class Row(NamedTuple):
    """One piece of text, with how its first and its other lines begin in the terminal."""

    text: str
    first: str = "  "
    then: str | None = None

    @property
    def empty(self) -> bool:
        return not self.text and not self.first.strip()

    @property
    def lines(self) -> list[str]:
        return [""] if self.empty else lines_of(self.text, self.first, self.then)


def banner(model: str, what: str) -> list[str]:
    if not model.startswith(SCRIPTED):
        return []
    text = (
        "SCRIPTED EXAMPLE. No model has read this idea. The replies were written beforehand, to "
        f"show how {what} looks and works. It says nothing about how good a real model would be."
    )
    return [*lines_of(text), ""]


def number(id: str) -> str:
    """Q3 is question 3. The others were never put to the owner and have no number."""
    return f"question {id[1:]}" if id.startswith("Q") else "one that we don't ask"


def letters(options: Sequence[int]) -> str:
    return " or ".join(LETTERS[n - 1] for n in options)


def source(one: Statement) -> str:
    if not one.asked:
        return f"You wrote ({one.source}): "
    who = "We suggested" if one.whose == "suggestion" else "You answered"
    return f"{who} ({number(one.source)}): "


def _suggested(best: Best, start: str = "We suggest") -> str:
    text = f"{start} {LETTERS[best.option - 1]}. {best.reason}"
    if best.simpler:
        text += f" This is much more work to build. The simpler way is {LETTERS[best.simpler - 1]}."
    return text


def _checks(asked: Question) -> list[str]:
    """What an option or its reason promises, and the test that would show it."""
    lines: list[str] = []
    for one in sorted(asked.promises, key=lambda one: one.option):
        letter = LETTERS[one.option - 1]
        if one.test:
            text = f"Promised by {letter}, so we test it: {one.line} The test: {one.test}"
        else:
            text = f"Promised by {letter}, but NOT CHECKED, as we have no test for it: {one.line}"
        lines += lines_of(text, "   ! ")
    return lines


def _losses(asked: Question, best: Best | None) -> list[str]:
    """What each answer gives up of what the owner wrote. First the one that we suggest."""
    lines: list[str] = []
    mine = best.option if best else 0
    for one in sorted(asked.losses, key=lambda one: (one.option != mine, one.option)):
        place = one.quote.source
        where = f"in sentence {place}" if place.isdigit() else f"as your answer to {number(place)}"
        lost = f"{'a part of ' * one.part}what you wrote {where}"
        text = f'With {LETTERS[one.option - 1]} you lose {lost}: "{one.quote.words}".'
        text += f" {one.what}" if one.what else ""
        if one.option == mine:
            text = f"TAKE CARE, this goes against your own words. {text} We found no better way."
        lines += lines_of(text, "   ! ")
    return lines


def _cant(asked: Question, best: Best | None) -> list[str]:
    """Said at the question, so that nobody signs what can't be built."""
    by = {int(one.what): one.needs for one in asked.beyond}
    texts = dict(enumerate(asked.options, 1))
    # A word in the option says so too, or only the model does.
    sure = {n: needs for n, needs in by.items() if able.sign(texts[n])}
    thought = {n: needs for n, needs in by.items() if n not in sure}
    doubts = {n: able.sign(text) for n, text in texts.items() if n not in by and able.sign(text)}
    rest = [n for n in texts if n not in by and n not in doubts]
    lines: list[str] = []
    if sure:
        text = f"THE TOOL CAN'T BUILD THIS YET: {_needs(sure)}. {able.TODAY}"
        if len(sure) == len(texts):
            text += " So it can build none of these answers."
        lines += lines_of(text, "   ! ")
    if thought:
        text = f"PERHAPS THE TOOL CAN'T BUILD THIS YET: the model says that {_needs(thought)}. "
        lines += lines_of(text + able.ONLY_THE_MODEL, "   ! ")
    if rest and best and best.option in by:
        lines += lines_of(f"What it can build now is {letters(rest)}.", "     ")
    if doubts:
        text = f"The words sound as if {_needs(doubts)}. The model says that isn't so. If you do "
        lines += lines_of(text + "want that, the tool can't build it yet.", "   ! ")
    return lines


def _needs(by: Mapping[int, str]) -> str:
    """ "a and c need a web page; b needs ..." """
    return "; ".join(
        f"{' and '.join(LETTERS[n - 1] for n in same)} need{'s' * (len(same) == 1)} "
        f"{able.CANT[needs]}"
        for needs in dict.fromkeys(by[n] for n in sorted(by))
        if (same := [n for n in sorted(by) if by[n] == needs])
    )


def shown_question(
    one: Question, before: Sequence[Statement], said: Mapping[str, Said] | None = None
) -> list[str]:
    """`said` holds the answers so far. Then only the suggestion that holds now is shown."""
    lines = [f"{one.id[1:]}. {HEADING[one.kind]}", ""]
    by = {statement.source: statement for statement in before}
    for place in dict.fromkeys(quote.source for quote in one.about):
        lines += lines_of(f'"{by[place].words}"', f"   {source(by[place])}")
    if turned := left_out(one.about):
        lines += lines_of(
            f'Take care: the model left out your "{turned}" when it quoted this. Does the question '
            "still fit?",
            "   ",
        )
    if one.about:
        lines.append("")
    if one.only_if and said is None:
        after = f"(Only if you answer {letters(one.only_if.options)} to "
        lines += lines_of(f"{after}{number(one.only_if.question)}.)", "   ")
    lines += [*lines_of(one.text, "   "), ""]
    for n, option in enumerate(one.options, 1):
        lines += lines_of(option, f"     {LETTERS[n - 1]}) ")
    lines.append("")
    best = suggestion(one, said or {})
    if best is None:
        lines += lines_of(f"We suggest nothing here. {one.reason}", "   ")
    elif best.because_of:
        start = f"Because of your answer to {number(best.because_of)}, we now suggest"
        lines += lines_of(_suggested(best, start), "   ")
    else:
        lines += lines_of(_suggested(best), "   ")
    for other in one.instead if said is None else ():
        start = f"If you answer {letters(other.options)} to {number(other.question)}, we suggest"
        changed = Best(other.suggested, other.reason, other.simpler, "")
        lines += lines_of(_suggested(changed, start), "   ")
    lines += _losses(one, best)
    lines += _cant(one, best)
    lines += _checks(one)
    if one.wrong:
        lines += lines_of(amounts.told(one.wrong), "   ! ")
    return [*lines, ""]


def _looked_for(kinds: Sequence[str]) -> str:
    return "; ".join(LOOK[kind][0] for kind in kinds)


def rest(batch: Batch, seen: int) -> str:
    """What was added to a batch whose first questions the owner has seen already."""
    new = batch.questions[seen:]
    many = f"{len(new)} MORE QUESTION{'S' * (len(new) != 1)}" if new else "NO MORE QUESTIONS"
    lines = [f"WE HAVE LOOKED AT THE REST: {many}", ""]
    lines += _by_weight(new, batch)
    lines += ["WHAT WE DID NOT ASK", "", *(_not_asked(batch) or ["  - Nothing."])]
    return "\n".join(line.rstrip() for line in lines) + "\n"


def _by_weight(some: Sequence[Question], batch: Batch) -> list[str]:
    lines: list[str] = []
    weighty = [one for one in some if not one.detail]
    details = [one for one in some if one.detail]
    if details:
        lines += [f"--- {len(weighty)} that change{'s' * (len(weighty) == 1)} the plan ---", ""]
    for question in weighty:
        lines += shown_question(question, batch.said)
    if details:
        lines += [f"--- {len(details)} detail{'s' * (len(details) != 1)} ---", ""]
        lines += lines_of(
            f'Each changes one small part, or hardly ever comes up. You can type "{LEAVE}". They '
            "then stand in the charter as our suggestions, and you still sign them."
        )
        lines.append("")
    for question in details:
        lines += shown_question(question, batch.said)
    return lines


def page(batch: Batch) -> str:
    """The whole batch as the owner reads it, before answering anything."""
    lines = banner(batch.model, "the page")
    idea = [one for one in batch.said if not one.asked]
    many = len(batch.questions)
    if batch.second:
        lines += [f"A SECOND AND LAST BATCH: {many} QUESTION{'S' * (many != 1)}", ""]
        lines += lines_of("We went over all your answers together. This is what they bring up.")
        lines.append("")
    else:
        lines += ["YOUR IDEA, SENTENCE BY SENTENCE", ""]
        needs = {one.what: one.needs for one in batch.beyond}
        for one in idea:
            lines += lines_of(one.words, f"{one.source:>4}  ")
            if one.source in needs:
                what = able.CANT[needs[one.source]]
                if able.sign(one.words):
                    text = f"THE TOOL CAN'T BUILD THIS YET: it needs {what}. {able.TODAY}"
                else:
                    text = (
                        f"PERHAPS THE TOOL CAN'T BUILD THIS YET: the model says it needs {what}. "
                    )
                    text += able.ONLY_THE_MODEL
                lines += lines_of(text, "      ! ")
            elif doubt := able.doubt(one.words, ""):
                lines += lines_of(doubt, "      ! ")
        lines.append("")
        if many:
            so_far = " SO FAR" if batch.more else ""
            lines += [f"{many} QUESTION{'S' * (many != 1)}{so_far}", ""]
            lines += lines_of(
                'For each one, type a letter or your own words. Type "any" if you don\'t mind, or '
                '"later" to leave it open. Pressing Enter is no answer, and nothing is taken as a '
                "yes."
            )
        elif batch.more:
            lines += lines_of("No question so far.")
        else:
            lines += lines_of("We have no question. That does not prove that nothing is open.")
        lines.append("")
    if batch.too_early:
        lines += lines_of(
            "Your idea still leaves the most basic things open, so we only ask about those now. "
            "Once you have answered, we ask about the details in a second batch."
        )
        lines.append("")
    lines += _by_weight(batch.questions, batch)
    if batch.more:
        lines += ["WE ARE STILL LOOKING", ""]
        lines += lines_of(
            f"You can answer these now. Meanwhile we look for: {_looked_for(batch.more)}. More "
            f"questions may follow, at most {FIRST} in all. The ones above stay as they are."
        )
        for thing in batch.not_looked:  # Also a contradiction that nobody could look for.
            lines += ["", *lines_of(NO_REPLY.format(thing))]
        return "\n".join(line.rstrip() for line in lines) + "\n"
    lines += ["WHAT WE DID NOT ASK", ""]
    lines += _not_asked(batch) or ["  - Nothing."]
    return "\n".join(line.rstrip() for line in lines) + "\n"


NO_REPLY = "The model gave no usable reply, so we did not look for: {}."


def _not_asked(batch: Batch) -> list[str]:
    lines: list[str] = []

    def add(text: str) -> None:
        lines.extend(lines_of(text, "  - "))

    kinds = {one.kind for one in batch.questions}
    looked = "clash" if batch.second else "contradiction"
    if LOOK[looked][0] not in batch.not_looked and looked not in kinds:
        # No code can know that there are none. A real model missed two that stood side by side.
        add(f"The model found no {LOOK[looked][0]}. It can miss them, so please look for yourself.")
    text = {one.id: one.text for one in (*batch.questions, *batch.later, *batch.waiting)}
    for clash in batch.unfit:
        which = " / ".join(text[id] for id in clash.questions)
        add(f"OUR SUGGESTIONS DON'T FIT TOGETHER HERE: {which} The reason: {clash.why}")
    for said in batch.answered:
        add(f"{said.text} You already said: {said.why}")
    for pair in batch.no_case:
        both = " / ".join(f'"{quote.words}"' for quote in pair)
        add(
            f"Perhaps these don't fit together: {both} The model thought so first, and then found "
            "no case in which following one breaks the other. Judge for yourself."
        )
    for folded in batch.folded:
        same = number(folded.why) if folded.why else "one that is answered"
        add(f"{folded.text} It is the same decision as {same}.")
    for left in batch.later:
        best = suggestion(left, {})
        if best:
            add(
                f"No room for: {left.text} We would take: {left.options[best.option - 1]} "
                "You will see it again in the charter, marked as our suggestion."
            )
    for wait in batch.waiting:
        then = "You can't sign before it is settled" if batch.second else "We ask it next"
        both = sides(wait.about, batch.said)
        add(f"No room yet for this, which only you can answer: {both} {then}.")
    for thing in batch.still_open:
        add(f"Still open, and we have no good question for it: {thing}.")
    if batch.too_early:
        add(f"For the second batch, once we know your answers: {', '.join(batch.too_early)}.")
    for thing in batch.not_looked:
        add(NO_REPLY.format(thing))
    for thrown in batch.thrown_out:
        add(f"Thrown out: {thrown.text} The reason: {thrown.why}.")
    return lines


def take_care(heard: Said) -> str:
    """Said at once if the owner's own words sound like something that can't be built."""
    if heard.how != "own words" or not (needs := able.sign(heard.words)):
        return ""
    return (
        f"Take care: this sounds as if it needs {able.CANT[needs]}, and the tool can't build that "
        f"yet. {able.TODAY}"
    )


def _ours(one: Question, how: How, said: Mapping[str, Said]) -> tuple[Said, str]:
    made = taken(one, how, said)
    return made, f"Question {one.id[1:]}: we take {LETTERS[(made.option or 1) - 1]}. {made.words}"


class Settled(NamedTuple):
    said: tuple[Said, ...]
    tell: list[str]  # What was settled now, for the owner to read.
    question: Question | None  # The next one that needs them.


def settled(batch: Batch, before: Sequence[Said], left_to_us: bool = False) -> Settled:
    """Goes through a batch up to the first question that only the owner can answer.

    Answers in `before` stay as they are. Only what they left to us follows a changed suggestion,
    and only a question that had no point before is asked now, if it has one.
    """
    said, tell = {one.question: one for one in before}, list[str]()
    for one in batch.questions:
        old = said.pop(one.id, None)
        if not applies(one, said):
            said[one.id] = Said(question=one.id, how="does not apply")
            if old is None or old.how != "does not apply":
                tell.append(
                    f"Question {one.id[1:]} has no point after your answers, so we skip it.\n"
                )
        elif old and old.how != "does not apply":
            said[one.id] = taken(one, old.how, said) if old.how in OURS else old
        elif one.detail and left_to_us and suggestion(one, said):
            said[one.id], text = _ours(one, "details", said)
            tell.append(text)
        else:
            return Settled(tuple(said.values()), tell, one)
    return Settled(tuple(said.values()), tell, None)


class Reply(NamedTuple):
    """What the owner typed at a question, as we understood it."""

    said: Said | None  # None if it was no answer.
    tell: list[str]
    details: bool = False  # They left the details of this batch to us.


def reply(one: Question, typed: str, said: Mapping[str, Said]) -> Reply:
    if leaves_details(typed):
        if not one.detail:
            text = "Noted for the details. This one changes the plan, so please answer it."
            return Reply(None, [text], details=True)
        if suggestion(one, said) is None:
            text = "Noted for the details. We have nothing to suggest here, so please answer it."
            return Reply(None, [text], details=True)
        made, text = _ours(one, "details", said)
        return Reply(made, [text, ""], details=True)
    heard = understood(one, typed, said)
    if isinstance(heard, str):
        return Reply(None, [heard])
    if heard.how == "any":
        made, text = _ours(one, "any", said)
        return Reply(made, [text, ""])
    return Reply(heard, [care, ""] if (care := take_care(heard)) else [""])


def answer(
    batch: Batch,
    ask_owner: Callable[[str], str],
    before: Sequence[Said] = (),
    tell: Callable[[str], None] = print,
) -> tuple[Said, ...]:
    """A whole batch, one question after the other. `ask_owner` has to reach a person."""
    left_to_us, said = False, tuple(before)
    while True:
        said, more, one = settled(batch, said, left_to_us)
        for text in more:
            tell(text)
        if one is None:
            return said
        by = {two.question: two for two in said}
        tell("\n".join(shown_question(one, batch.said, by)))
        heard = Reply(None, [])
        while heard.said is None:
            heard = reply(one, ask_owner(your_answer(one)), by)
            left_to_us = left_to_us or heard.details
            for text in heard.tell:
                tell(text)
        said = (*said, heard.said)


def your_answer(one: Question) -> str:
    return f"Your answer to question {one.id[1:]}: "
