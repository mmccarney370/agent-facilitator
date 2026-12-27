"""What was asked and answered so far, and what follows from it: the owner's words, all in one list.

Every later question and every line of the charter names a place in this list. So it can always be
said what is the owner's own word, what they chose, and what is only a suggestion of ours.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal, NamedTuple

from facilitator.planner.idea import Part, Statement, plain, shown
from facilitator.planner.questions import SETTLES, Batch, Question

LETTERS = "abcde"
LEAVE = "use your suggestions for the details"
_LEAVE = {plain(LEAVE), plain("use your suggestions for details")}

DETAILS, ALL = "details", "all details"  # What the owner types to read more.
_OPENS = {plain(one): DETAILS for one in (DETAILS, "detail", "show details")} | {
    plain(one): ALL for one in (ALL, "details all", "show all details")
}

How = Literal["option", "own words", "any", "details", "not asked", "later", "does not apply"]
OURS: tuple[How, ...] = ("any", "details", "not asked")  # Then it is our suggestion that counts.


class Said(Part):
    """The owner's answer to one question, or what stands in for it."""

    question: str
    how: How
    option: int | None = None
    words: str = ""


class Best(NamedTuple):
    """The suggestion that holds after the answers so far."""

    option: int
    reason: str
    simpler: int | None
    because_of: str  # The question whose answer changed it, or nothing.


def suggestion(question: Question, said: Mapping[str, Said]) -> Best | None:
    if question.suggested is None:
        return None
    for other in question.instead:
        before = said.get(other.question)
        if before and before.option in other.options:
            return Best(other.suggested, other.reason, other.simpler, other.question)
    return Best(question.suggested, question.reason, question.simpler, "")


def applies(question: Question, said: Mapping[str, Said]) -> bool:
    """Does an earlier answer leave this question without a point? In doubt it is asked."""
    if question.only_if is None:
        return True
    before = said.get(question.only_if.question)
    if before is None or before.how in ("own words", "later"):
        return True
    return before.option in question.only_if.options


def taken(question: Question, how: How, said: Mapping[str, Said]) -> Said:
    """Our suggestion, for a question that the owner left to us."""
    best = suggestion(question, said)
    if best is None:
        raise ValueError(f"nothing is suggested for {question.id}")
    words = question.options[best.option - 1]
    return Said(question=question.id, how=how, option=best.option, words=words)


def understood(
    question: Question, typed: str, said: Mapping[str, Said] | None = None
) -> Said | str:
    """What an answer means, or what to say to the owner if it means nothing."""
    text = shown(typed).strip()
    word = text.casefold().rstrip(").")
    if not text:
        return 'Enter is no answer. To leave it open, type "later".'
    if word == "any" and question.suggested is None:
        return 'We have nothing to suggest here, so "any" settles nothing. Which one is it?'
    if word == "any":
        return taken(question, "any", said or {})
    if word == "later":
        return Said(question=question.id, how="later")
    if opens(text):
        return "That shows the details, and is no answer."
    if len(word) == 1 and word.isalpha():
        number = LETTERS.find(word) + 1
        if 1 <= number <= len(question.options):
            words = question.options[number - 1]
            return Said(question=question.id, how="option", option=number, words=words)
        last = LETTERS[len(question.options) - 1]
        return f"There is no answer {word}. The letters go from a to {last}."
    if word in ("yes", "y", "no", "ok", "okay", "sure"):
        return f'"{text}" does not say which answer you mean. Type its letter, or your own words.'
    return Said(question=question.id, how="own words", words=text)


def opens(typed: str) -> str:
    """DETAILS or ALL, if the owner wants to read more. Else nothing."""
    return _OPENS.get(plain(typed), "")


def leaves_details(typed: str) -> bool:
    return plain(typed) in _LEAVE


class Talk(Part):
    """One idea, with at most two batches of questions and the answers to them."""

    batches: tuple[Batch, ...]
    answers: tuple[Said, ...] = ()

    @property
    def idea(self) -> tuple[Statement, ...]:
        return tuple(one for one in self.batches[0].said if not one.asked)

    def questions(self) -> dict[str, Question]:
        """Those that were put to the owner."""
        return {one.id: one for batch in self.batches for one in batch.questions}

    def all_said(self) -> dict[str, Said]:
        """The answers, and our suggestion for each question that there was no room for."""
        said = {one.question: one for one in self.answers}
        for batch in self.batches:
            for one in batch.later:
                if one.id in said:
                    continue  # The owner decided it while reading the charter.
                if not applies(one, said):
                    said[one.id] = Said(question=one.id, how="does not apply")
                else:
                    said[one.id] = taken(one, "not asked", said)
        return said

    def statements(self) -> tuple[Statement, ...]:
        """Everything that counts now: the sentences, then each answer."""
        said, replaced = self.all_said(), dict[str, str]()
        for one in self.questions().values():
            answer = said.get(one.id)
            if one.kind == "contradiction" and answer and answer.words:
                replaced |= {quote.source: one.id for quote in one.about}
        everything = {
            **self.questions(),
            **{one.id: one for batch in self.batches for one in batch.later},
        }
        found = [
            one.model_copy(update={"replaced_by": replaced.get(one.source, "")})
            for one in self.idea
        ]
        for id, one in everything.items():
            answer = said.get(id)
            if answer is None or not answer.words:
                continue
            whose = {"option": "choice", "own words": "words"}.get(answer.how, "suggestion")
            found.append(
                Statement.model_validate(
                    {"source": id, "words": answer.words, "whose": whose, "asked": one.text}
                )
            )
        return tuple(found)

    def left_open(self) -> tuple[Question, ...]:
        """What the owner wants to decide later."""
        said = {one.question: one for one in self.answers}
        return tuple(
            one for id, one in self.questions().items() if id in said and said[id].how == "later"
        )

    def decided(self) -> tuple[frozenset[str], ...]:
        """The places that a contradiction or a clash was about, and that the owner has settled."""
        said = {one.question: one for one in self.answers}
        return tuple(
            frozenset(quote.source for quote in one.about)
            for id, one in self.questions().items()
            if one.kind in SETTLES and id in said and said[id].words
        )

    def decided_later(self, question: Question, heard: Said) -> Talk:
        """With the owner's answer to a suggestion that they first saw in the charter."""
        batches, id = self.batches, question.id
        if id not in {one.id for batch in batches for one in batch.later}:
            # It came up while the charter was drafted, so no batch knows it yet.
            last = batches[-1]
            # Never the number of one that is still there: some may have been taken back.
            used = [int(one.id[1:]) for one in last.later if one.id.startswith("D")]
            id = f"D{1 + max(used, default=0)}"
            later = (*last.later, question.model_copy(update={"id": id}))
            batches = (*batches[:-1], last.model_copy(update={"later": later}))
        kept = tuple(one for one in self.answers if one.question != id)
        return Talk(batches=batches, answers=(*kept, heard.model_copy(update={"question": id})))

    def without(self, id: str) -> Talk:
        """With one answer taken back, and all that was asked because of it."""
        gone = {id}
        for one in self.batches[-1].questions if len(self.batches) > 1 else ():
            if any(quote.source in gone for quote in one.about):
                gone.add(one.id)
        for one in (one for batch in self.batches for one in batch.later):
            if any(quote.source in gone for quote in one.about):
                gone.add(one.id)  # What was decided about it no longer counts.
        batches = tuple(
            batch.model_copy(
                update={
                    "questions": tuple(
                        one for one in batch.questions if one.id not in gone or one.id == id
                    ),
                    # If it still comes up, it is found again.
                    "later": tuple(
                        one
                        for one in batch.later
                        if one.id not in gone or not one.id.startswith("D")
                    ),
                }
            )
            for batch in self.batches
        )
        kept = tuple(one for one in self.answers if one.question not in gone)
        return Talk(batches=batches, answers=kept)
