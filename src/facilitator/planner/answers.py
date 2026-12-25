"""What the owner sees of the questions, and what their answers mean.

The page shows the owner's own sentences first, then each question with the words it is about, the
possible answers, one suggestion and its reason, and last what was not asked and why. Only a letter
or the owner's own words are an answer.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from textwrap import wrap
from typing import Literal

from facilitator.planner.idea import Part, shown
from facilitator.planner.questions import HEADING, LOOK, SCRIPTED, Batch, Question

WIDTH = 92
LETTERS = "abcd"


def _lines(text: str, first: str = "", then: str | None = None) -> list[str]:
    after = " " * len(first) if then is None else then
    return wrap(
        text, WIDTH, initial_indent=first, subsequent_indent=after, break_on_hyphens=False
    ) or [first.rstrip()]


def _shown_question(one: Question, batch: Batch) -> list[str]:
    lines = [f"{one.id[1:]}. {HEADING[one.kind]}", ""]
    for number in dict.fromkeys(quote.sentence for quote in one.about):
        lines += _lines(f'"{batch.idea[number - 1]}"', f"   You wrote ({number}): ")
    if one.about:
        lines.append("")
    if one.only_if:
        answers = " or ".join(LETTERS[n - 1] for n in one.only_if.options)
        lines += _lines(
            f"(Only if you answer {answers} to question {one.only_if.question[1:]}.)", "   "
        )
    lines += [*_lines(one.text, "   "), ""]
    for n, option in enumerate(one.options, 1):
        lines += _lines(option, f"     {LETTERS[n - 1]}) ")
    lines.append("")
    if one.suggested is None:
        lines += _lines(f"We suggest nothing here. {one.reason}", "   ")
    else:
        lines += _lines(f"We suggest {LETTERS[one.suggested - 1]}. {one.reason}", "   ")
    return [*lines, ""]


def page(batch: Batch) -> str:
    """The whole batch as the owner reads it, before answering anything."""
    lines: list[str] = []
    if batch.model.startswith(SCRIPTED):
        lines += [
            *_lines(
                "SCRIPTED EXAMPLE. No model has read this idea. The replies were written "
                "beforehand, to show how the page looks and works. It says nothing about how good "
                "a real model's questions would be."
            ),
            "",
        ]
    lines += ["YOUR IDEA, SENTENCE BY SENTENCE", ""]
    for n, one in enumerate(batch.idea, 1):
        lines += _lines(one, f"{n:>4}  ")
    lines.append("")
    many = len(batch.questions)
    if not many:
        lines += _lines("We have no question. That does not prove that nothing is open.")
        lines.append("")
    else:
        lines += [f"{many} QUESTION{'S' * (many != 1)}, THE WEIGHTIEST FIRST", ""]
        lines += _lines(
            'For each one, type a letter or your own words. Type "any" if you don\'t mind, or '
            '"later" to leave it open. Pressing Enter is no answer, and nothing is taken as a yes.'
        )
        lines.append("")
    if batch.too_early:
        lines += _lines(
            "Your idea still leaves the most basic things open, so we only ask about those. A few "
            "more sentences from you would help more than any question of ours: what does a normal "
            "use look like, from start to end?"
        )
        lines.append("")
    for question in batch.questions:
        lines += _shown_question(question, batch)
    contradictions = any(one.kind == "contradiction" for one in batch.questions)
    looked = LOOK["contradiction"][0] not in batch.not_looked
    lines += ["WHAT WE DID NOT ASK", ""]
    if looked and not contradictions:
        lines += _lines("We looked for contradictions in your text and found none.", "  - ")
    for one_said in batch.answered:
        lines += _lines(f"{one_said.text} You already wrote: {one_said.why}", "  - ")
    for one_folded in batch.folded:
        same = f"question {one_folded.why[1:]}" if one_folded.why else "one that is answered"
        lines += _lines(f"{one_folded.text} It is the same decision as {same}.", "  - ")
    for left in batch.later:
        assert left.suggested is not None  # noqa: S101 - those without one are still open
        lines += _lines(
            f"No room for: {left.text} We would take: {left.options[left.suggested - 1]} "
            "You will see it again in the charter, marked as our suggestion.",
            "  - ",
        )
    for open_thing in batch.still_open:
        lines += _lines(f"Still open, and we have no good question for it: {open_thing}.", "  - ")
    if batch.too_early:
        listed = ", ".join(batch.too_early)
        lines += _lines(f"Too early to look for, as it depends on your answers: {listed}.", "  - ")
    for thing in batch.not_looked:
        lines += _lines(f"The model gave no usable reply, so we did not look for: {thing}.", "  - ")
    for thrown in batch.thrown_out:
        lines += _lines(f"Thrown out: {thrown.text} The reason: {thrown.why}.", "  - ")
    if lines[-1] == "":
        lines += ["  - Nothing."]
    return "\n".join(line.rstrip() for line in lines) + "\n"


How = Literal["option", "own words", "any", "later", "does not apply"]


class Said(Part):
    """The owner's answer to one question."""

    question: str
    how: How
    option: int | None = None
    words: str = ""


def understood(question: Question, typed: str) -> Said | str:
    """What an answer means, or what to say to the owner if it means nothing."""
    said = shown(typed).strip()
    word = said.casefold().rstrip(").")
    if not said:
        return 'Enter is no answer. To leave it open, type "later".'
    if word == "any" and question.suggested is None:
        return 'We have nothing to suggest here, so "any" settles nothing. Which one is it?'
    if word in ("any", "later"):
        return Said(question=question.id, how="any" if word == "any" else "later")
    if len(word) == 1 and word.isalpha():
        number = LETTERS.find(word) + 1
        if 1 <= number <= len(question.options):
            return Said(
                question=question.id,
                how="option",
                option=number,
                words=question.options[number - 1],
            )
        last = LETTERS[len(question.options) - 1]
        return f"There is no answer {word}. The letters go from a to {last}."
    if word in ("yes", "y", "no", "ok", "okay", "sure"):
        return f'"{said}" does not say which answer you mean. Type its letter, or your own words.'
    return Said(question=question.id, how="own words", words=said)


def applies(question: Question, said: Mapping[str, Said]) -> bool:
    """Does an earlier answer leave this question without a point? In doubt it is asked."""
    if question.only_if is None:
        return True
    before = said.get(question.only_if.question)
    if before is None or before.how in ("own words", "any", "later"):
        return True
    return before.how == "option" and before.option in question.only_if.options


def answer(batch: Batch, ask_owner: Callable[[str], str]) -> tuple[Said, ...]:
    """Take the owner's answers, one by one. `ask_owner` has to reach a person."""
    said: dict[str, Said] = {}
    for one in batch.questions:
        if not applies(one, said):
            said[one.id] = Said(question=one.id, how="does not apply")
            continue
        heard: Said | str = ""
        while isinstance(heard, str):
            if heard:
                print(heard)
            heard = understood(one, ask_owner(f"{one.id[1:]}. {one.text} "))
        said[one.id] = heard
    return tuple(said.values())
