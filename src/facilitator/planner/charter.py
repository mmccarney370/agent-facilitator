"""The draft charter: what the owner asks for, line by line, in words that they can sign.

A model writes the lines. Plain code makes sure of this:

- **Each line names where it comes from,** with words that really stand there. Others are thrown
  out and listed.
- **No answer gets lost.** One that no line rests on gets a line of its own, in the words of the
  question and the answer. Sentences without a line are listed.
- **Our suggestions stand apart** from the owner's words and choices, also those that there was no
  room to ask about. A line that needs one of them stands with them.
- **What an answer replaced does not come back.** A line on such a sentence has to rest on the
  answer too.
- **A number that the owner never gave is marked.** So are other words that a second look finds.
- **Promises become lines,** with a test or marked as not checked.
- **What doesn't fit together can't be signed.** Neither can a charter that was not looked through.

What code can't do: tell whether a line says what the owner meant. That is what reading and signing
is for.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal

from facilitator.planner import wording as w
from facilitator.planner.answers import banner, lines_of
from facilitator.planner.idea import Part, Quote, Statement, plain, quoted, shown
from facilitator.planner.questions import SETTLES, NotAsked, Question, numbered, opened, rows_of
from facilitator.planner.second import clashes_left
from facilitator.planner.talk import OURS, Talk
from facilitator.verify.reviewer import Ask, NoAnswer

Group = Literal["yours", "promise", "ours"]
TITLES: dict[Group, str] = {
    "yours": "YOUR WORDS AND YOUR CHOICES",
    "promise": "WHAT THESE ANSWERS PROMISE",
    "ours": "OUR SUGGESTIONS, WHICH YOU HAVE NOT CHOSEN YOURSELF",
}
_NUMBER = re.compile(r"\d+(?:[.,:]\d+)*")


class Line(Part):
    number: int = 0
    group: Group
    text: str
    example: str = ""  # How the owner could see that it is met. Empty: not checked.
    sources: tuple[Quote, ...] = ()  # Empty only if the owner wrote the line.
    added: tuple[str, ...] = ()  # Words that the owner never said.


class Charter(Part):
    model: str
    said: tuple[Statement, ...]
    lines: tuple[Line, ...]
    left_open: tuple[tuple[str, str], ...] = ()  # The question's id and its text.
    unsettled: tuple[str, ...] = ()  # Nothing can be signed before these are settled.
    unused: tuple[str, ...] = ()  # Sentences that no line rests on.
    thrown_out: tuple[NotAsked, ...] = ()
    not_looked: tuple[str, ...] = ()
    signature: str = ""

    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json(exclude={"signature"}).encode()).hexdigest()


class NotSigned(Exception):
    """The charter was never signed, or was changed afterwards."""


def _line(row: object, said: Sequence[Statement]) -> Line | str:
    """A line that can be shown to the owner, or what is wrong with it."""
    if not isinstance(row, dict) or not isinstance(row.get("from"), list):
        return "it is not in the form that was asked for"
    text, example = shown(str(row.get("text", ""))), shown(str(row.get("example", "")))
    if not plain(text):
        return "it says nothing"
    if len(text.split()) > 45 or len(example.split()) > 65:
        return "it is too long to be read easily"
    sources = [quoted(one, said) for one in row["from"]]
    if not sources:
        return "it does not say where it comes from"
    real = tuple(one for one in sources if one)
    if len(real) < len(sources):
        return "it names words that are not in that place"
    by = {one.source: one for one in said}
    named = {one.source for one in real}
    for one in real:
        settled = by[one.source].replaced_by
        if settled and settled not in named:
            return f"it rests on a sentence that your answer to question {settled[1:]} replaced"
    # One suggestion is enough: the owner has not chosen what the line says.
    ours = any(by[source].whose == "suggestion" for source in named)
    known = " ".join(f"{by[source].words} {by[source].asked}" for source in named)
    numbers = set(_NUMBER.findall(known))
    added = tuple(dict.fromkeys(n for n in _NUMBER.findall(text) if n not in numbers))
    return Line(
        group="ours" if ours else "yours", text=text, example=example, sources=real, added=added
    )


def _by_itself(one: Statement) -> Line:
    """An answer that no line rests on, in the words of the question and the answer."""
    return Line(
        group="ours" if one.whose == "suggestion" else "yours",
        text=f"{one.asked} {one.words}",
        sources=(Quote(source=one.source, words=one.words),),
    )


def _promises(talk: Talk) -> list[Line]:
    """What the chosen options say will be so."""
    said, found = talk.all_said(), list[Line]()
    later = {one.id: one for batch in talk.batches for one in batch.later}
    for id, question in {**talk.questions(), **later}.items():
        answer = said.get(id)
        for one in question.promises if answer else ():
            if answer and answer.option == one.option:
                source = Quote(source=id, words=answer.words)
                found.append(
                    Line(group="promise", text=one.line, example=one.test, sources=(source,))
                )
    return found


def _sides(question: Question) -> str:
    return " / ".join(f'"{quote.words}"' for quote in question.about)


def _unsettled(talk: Talk, clashes: Sequence[Question]) -> list[str]:
    found = [f"These don't fit together: {_sides(one)} {one.text}" for one in clashes]
    found += [
        f"You left question {one.id[1:]} open, but both can't hold: {_sides(one)}"
        for one in talk.left_open()
        if one.kind in SETTLES
    ]
    found += [
        f"There was no room to ask about this: {_sides(one)}" for one in talk.batches[-1].waiting
    ]
    said = talk.all_said()
    for batch in talk.batches:
        by = {one.id: one for one in (*batch.questions, *batch.later)}
        for unfit in batch.unfit:
            taken = [said.get(id) for id in unfit.questions]
            if all(one and one.how in OURS for one in taken):
                which = " / ".join(by[id].text for id in unfit.questions if id in by)
                found.append(f"Our own suggestions don't fit together: {which} {unfit.why}")
    return found


async def draft(talk: Talk, ask: Ask, seed: int = 0) -> Charter:
    """The charter as the owner reads it before signing."""
    said = talk.statements()
    everything = {
        "said": numbered(said),
        "open": opened([one.text for one in talk.left_open()]),
    }
    lines, thrown_out, not_looked = list[Line](), list[NotAsked](), list[str]()
    promised = _promises(talk)
    listed = "\n".join(f"- {one.text}" for one in promised) or "(none)"
    try:
        form = w.rows("charter", **w.CHARTER_FORM)
        rows = rows_of(
            await ask(w.CHARTER.format(**everything, promised=listed), form, seed), "lines"
        )
    except NoAnswer:
        rows = []
        not_looked.append("lines for what you wrote")
    for row in rows:
        made = _line(row, said)
        if isinstance(made, str):
            text = str(row.get("text", "")) if isinstance(row, dict) else ""
            thrown_out.append(NotAsked(text=shown(text)[:300] or "(no text)", why=made))
        elif plain(made.text) not in {plain(one.text) for one in lines}:
            lines.append(made)
    if lines:
        listed = "\n".join(
            f"{n}. {one.text}\n"
            + "\n".join(f"   - {by.told()}" for by in said if by.source in _places(one))
            for n, one in enumerate(lines, 1)
        )
        try:
            form = w.rows("added", **w.ADDED_FORM)
            for row in rows_of(await ask(w.ADDED.format(listed=listed), form, seed), "lines"):
                _mark(lines, row)
        except NoAnswer:
            not_looked.append("words in the lines that you never said")
    used = {place for one in lines for place in _places(one)}
    lines += [_by_itself(one) for one in said if one.asked and one.source not in used]
    lines += promised
    clashes = await clashes_left(talk, ask, seed)
    if clashes is None:
        not_looked.append(w.LOOK["clash"][0])
    return _numbered(
        Charter(
            model=talk.batches[0].model,
            said=said,
            lines=tuple(lines),
            left_open=tuple((one.id, one.text) for one in talk.left_open()),
            unsettled=tuple(_unsettled(talk, clashes or ())),
            unused=tuple(
                one.source
                for one in said
                if not one.asked and one.source not in used and not one.replaced_by
            ),
            thrown_out=tuple(thrown_out),
            not_looked=tuple(not_looked),
        )
    )


def _places(one: Line) -> set[str]:
    return {quote.source for quote in one.sources}


def _mark(lines: list[Line], row: object) -> None:
    number, words = (row.get("number"), row.get("words")) if isinstance(row, dict) else (0, "")
    if not isinstance(number, int) or not 1 <= number <= len(lines) or not isinstance(words, str):
        return
    one = lines[number - 1]
    if plain(words) and plain(words) in plain(one.text):
        lines[number - 1] = one.model_copy(update={"added": (*one.added, shown(words))})


def _numbered(charter: Charter) -> Charter:
    ordered = [one for group in TITLES for one in charter.lines if one.group == group]
    lines = tuple(one.model_copy(update={"number": n}) for n, one in enumerate(ordered, 1))
    return charter.model_copy(update={"lines": lines, "signature": ""})


def reworded(charter: Charter, own: Mapping[str, str]) -> Charter:
    """With the owner's own words for some lines. A line that is gone by now is added again."""
    lines = list(charter.lines)
    for old, words in own.items():
        new = Line(group="yours", text=words)
        place = next((n for n, one in enumerate(lines) if one.text == old), len(lines))
        lines[place : place + 1] = [new]
    return _numbered(charter.model_copy(update={"lines": tuple(lines)}))


def why_not(charter: Charter) -> list[str]:
    """What keeps the charter from being signed."""
    return [
        *charter.unsettled,
        *(
            f"The model gave no usable reply, so we did not look for: {one}."
            for one in charter.not_looked
        ),
        *(["It has no line."] if not charter.lines else []),
    ]


def sign(charter: Charter) -> Charter:
    """Only the owner may cause this to run."""
    if reasons := why_not(charter):
        raise ValueError("this charter can't be signed yet:\n  - " + "\n  - ".join(reasons))
    return charter.model_copy(update={"signature": charter.digest()})


def save(path: Path, charter: Charter) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(charter.model_dump_json(indent=2) + "\n")
    path.with_suffix(".txt").write_text(page(charter))


def load_signed(path: Path) -> Charter:
    """For anything that acts on it."""
    charter = Charter.model_validate_json(path.read_text())
    if not charter.signature or charter.signature != charter.digest():
        raise NotSigned(str(path))
    return charter


def _from(quote: Quote, by: Mapping[str, Statement]) -> str:
    one, asked = by[quote.source], quote.source.startswith("Q")
    if not one.asked:
        return f'From your sentence {quote.source}: "{quote.words}"'
    if one.whose == "suggestion" and asked:
        return f'From our suggestion for question {quote.source[1:]}: "{quote.words}"'
    if one.whose == "suggestion":
        return f'From our suggestion. We did not ask you "{one.asked}": "{quote.words}"'
    return f'From your answer to question {quote.source[1:]}: "{quote.words}"'


def page(charter: Charter) -> str:
    by = {one.source: one for one in charter.said}
    lines = [*banner(charter.model, "the charter"), "CHARTER: WHAT YOU ASK FOR", ""]
    lines += lines_of(
        "The program is built from these lines alone. Each one says where it comes from, and how "
        "you could see that it is met. If a line is not what you mean, change it before you sign."
    )
    lines.append("")
    if reasons := why_not(charter):
        lines += ["YOU CAN'T SIGN THIS YET", ""]
        for reason in reasons:
            lines += lines_of(reason, "  - ")
        lines.append("")
    for group, title in TITLES.items():
        some = [one for one in charter.lines if one.group == group]
        if not some:
            continue
        lines += [title, ""]
        for one in some:
            lines += lines_of(one.text, f"{one.number:>3}. ")
            for quote in one.sources:
                lines += lines_of(_from(quote, by), "     ", "       ")
            if not one.sources:
                lines.append("     In your own words, written into the charter.")
            if one.added:
                words = ", ".join(f'"{word}"' for word in one.added)
                lines += lines_of(f"ADDED BY US, you never said it: {words}", "     ", "       ")
            if one.example:
                lines += lines_of(f"You see it like this: {one.example}", "     ", "       ")
            else:
                lines.append("     NOT CHECKED: we have no example that would show it.")
            lines.append("")
    lines += ["LEFT OPEN BY YOU", ""]
    for id, text in charter.left_open:
        lines += lines_of(
            f"Question {id[1:]}: {text} We ask you again before anything that needs the answer is "
            "built.",
            "  - ",
        )
    lines += [] if charter.left_open else ["  - Nothing."]
    lines += ["", "WHAT GAVE NO LINE", ""]
    for source in charter.unused:
        lines += lines_of(f'Your sentence {source}: "{by[source].words}"', "  - ")
    for thrown in charter.thrown_out:
        lines += lines_of(f"Thrown out: {thrown.text} The reason: {thrown.why}.", "  - ")
    lines += [] if charter.unused or charter.thrown_out else ["  - Nothing."]
    signed = f"Signed. {charter.signature[:16]}" if charter.signature else "Not signed."
    return "\n".join(line.rstrip() for line in [*lines, "", signed]) + "\n"
