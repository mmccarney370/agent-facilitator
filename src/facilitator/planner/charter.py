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
- **Each line is looked at with each other one,** for cases that nobody decided. We suggest what
  happens then. What is still open is named.
- **A number that the owner never gave is marked.** So are other words that a second look finds.
- **Promises become lines,** with a test or marked as not checked. One of the most or the least
  says how far it holds.
- **What the tool can't build yet is named** before the owner signs.
- **What doesn't fit together can't be signed.** Neither can a charter that was not looked through,
  or one with a line that still needs the owner's decision.

What code can't do: tell whether a line says what the owner meant. That is what reading and signing
is for.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

from facilitator.planner import able, amounts, gaps
from facilitator.planner import wording as w
from facilitator.planner.answers import banner, lines_of
from facilitator.planner.idea import Part, Quote, Statement, holds, shown, sides
from facilitator.planner.lines import Group, Line, written
from facilitator.planner.questions import SETTLES, NotAsked, Question
from facilitator.planner.second import clashes_left, suggested
from facilitator.planner.talk import OURS, Talk, suggestion
from facilitator.planner.wording import rows_of
from facilitator.verify.reviewer import Ask, NoAnswer

TITLES: dict[Group, str] = {
    "decide": "PLEASE DECIDE: WE NEVER ASKED YOU ABOUT THESE",
    "yours": "YOUR WORDS AND YOUR CHOICES",
    "promise": "WHAT THESE ANSWERS PROMISE",
    "ours": "WHAT YOU LEFT TO US, AND SMALL THINGS THAT WE CHOSE",
    "always": "WHAT ALWAYS HAS TO HOLD, ADDED BY US",
}
DECIDED = "YOU DECIDED TO KEEP THESE, AS WE SUGGESTED THEM"


class Ours(Part):
    """A suggestion that stands in the charter, although nobody asked the owner about it."""

    question: Question
    option: int
    reason: str

    @property
    def small(self) -> bool:
        """No result would be different. The model judges that, so the other answers are shown.

        A detail that changes a result is not small: it only is little work to change.
        """
        return self.question.matters == "comfort"

    @property
    def others(self) -> list[str]:
        return [one for n, one in enumerate(self.question.options, 1) if n != self.option]


class Charter(Part):
    model: str
    said: tuple[Statement, ...]
    lines: tuple[Line, ...]
    left_open: tuple[tuple[str, str], ...] = ()  # The question's id and its text.
    ours: tuple[Ours, ...] = ()
    open_cases: tuple[str, ...] = ()  # Nothing says what happens then.
    unsettled: tuple[str, ...] = ()  # Nothing can be signed before these are settled.
    unused: tuple[str, ...] = ()  # Sentences that no line rests on.
    thrown_out: tuple[NotAsked, ...] = ()
    not_looked: tuple[str, ...] = ()
    kept: tuple[str, ...] = ()  # Lines that the owner decided to keep, by all that they say.
    pairs: int = 0  # How many different pairs of its lines were looked at together.
    signature: str = ""

    @property
    def all_pairs(self) -> int:
        return len(self.lines) * (len(self.lines) - 1) // 2

    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json(exclude={"signature"}).encode()).hexdigest()


class NotSigned(Exception):
    """The charter was never signed, or was changed afterwards."""


class Own(NamedTuple):
    """A line in the owner's own words, and how they would see that it is met."""

    text: str
    test: str = ""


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


def _ours(talk: Talk) -> tuple[Ours, ...]:
    said, found = talk.all_said(), list[Ours]()
    for one in (one for batch in talk.batches for one in batch.later):
        best = suggestion(one, said)
        if best and said[one.id].how == "not asked":
            found.append(Ours(question=one, option=best.option, reason=best.reason))
    return tuple(found)


def _unsettled(talk: Talk, clashes: Sequence[Question]) -> list[str]:
    everything = talk.statements()
    found = [
        f"These don't fit together: {sides(one.about, everything)} {one.text}" for one in clashes
    ]
    found += [
        f"You left question {one.id[1:]} open, but both can't hold: {sides(one.about, everything)}"
        for one in talk.left_open()
        if one.kind in SETTLES
    ]
    found += [
        f"There was no room to ask about this: {sides(one.about, everything)}"
        for one in talk.batches[-1].waiting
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


async def draft(talk: Talk, ask: Ask, seed: int = 0, seen: gaps.Seen | None = None) -> Charter:
    """The charter as the owner reads it before signing. `seen` holds pairs looked at before."""
    seen = gaps.Seen() if seen is None else seen
    seen.forget()
    not_looked = list[str]()
    promised = _promises(talk)
    lines, thrown_out, replied = await written(talk, ask, seed, promised)
    cases, lost = await gaps.cases([*lines, *promised], ask, seed, seen)
    if cases:
        talk = await suggested(talk, cases, ask, seed)
        promised = _promises(talk)
        lines, thrown_out, replied = await written(talk, ask, seed, promised)
        cases, lost = await gaps.cases([*lines, *promised], ask, seed, seen)
    said = talk.statements()
    not_looked += [] if replied else ["lines for what you wrote"]
    if lines:
        listed = "\n".join(
            f"{n}. {one.text}\n"
            + "\n".join(f"   - {by.told()}" for by in said if by.source in one.places)
            for n, one in enumerate(lines, 1)
        )
        try:
            form = w.rows("added", **w.ADDED_FORM)
            for row in rows_of(await ask(w.ADDED.format(listed=listed), form, seed), "lines"):
                _mark(lines, row)
        except NoAnswer:
            not_looked.append("words in the lines that you never said")
    used = {place for one in lines for place in one.places}
    lines += promised
    await gaps.limits(lines, ask, seed)
    rules = await gaps.always(lines, ask, seed)
    if rules is None:
        not_looked.append("what always has to hold")
    if rules:
        # They are lines like the others, so they are looked at with each of them too.
        more, lost = await gaps.cases([*lines, *rules], ask, seed, seen, rounding=False)
        cases = list(dict.fromkeys([*cases, *more]))
        lines += rules
    not_looked += lost
    not_looked += [] if await _amounts(lines, ask, seed) else ["amounts that don't come out"]
    needs, replied = await able.beyond([one.text for one in lines], ask, seed)
    not_looked += [] if replied else ["what the tool can't build yet"]
    lines = [one.model_copy(update={"beyond": needs.get(n, "")}) for n, one in enumerate(lines)]
    ours = _ours(talk)
    big = {one.question.id for one in ours if not one.small}
    lines = [
        one.model_copy(update={"group": "decide"})
        if one.group == "ours" and one.places & big
        else one
        for one in lines
    ]
    clashes = await clashes_left(talk, ask, seed)
    if clashes is None:
        not_looked.append(w.LOOK["clash"][0])
    return _numbered(
        Charter(
            model=talk.batches[0].model,
            said=said,
            lines=tuple(lines),
            left_open=tuple((one.id, one.text) for one in talk.left_open()),
            ours=ours,
            open_cases=tuple(cases),
            unsettled=tuple(_unsettled(talk, clashes or ())),
            unused=tuple(
                one.source
                for one in said
                if not one.asked and one.source not in used and not one.replaced_by
            ),
            thrown_out=tuple(thrown_out),
            not_looked=tuple(not_looked),
        ),
        seen,
    )


async def _amounts(lines: list[Line], ask: Ask, seed: int) -> bool:
    """Works out the numbers in the examples and tests. The lines themselves are not changed."""
    groups = [
        amounts.Group([one.example, one.limit.test if one.limit else ""], context=one.text)
        for one in lines
    ]
    replied = await amounts.check(groups, ask, seed)
    for n, (one, group) in enumerate(zip(lines, groups, strict=True)):
        example, test = group.texts
        limit = one.limit and one.limit.model_copy(update={"test": test})
        new = {"example": example, "limit": limit, "wrong": tuple(group.wrong)}
        lines[n] = one.model_copy(update=new)
    return replied


def _mark(lines: list[Line], row: object) -> None:
    number, words = (row.get("number"), row.get("words")) if isinstance(row, dict) else (0, "")
    if not isinstance(number, int) or not 1 <= number <= len(lines) or not isinstance(words, str):
        return
    one = lines[number - 1]
    if holds(words, one.text):
        lines[number - 1] = one.model_copy(update={"added": (*one.added, shown(words))})


def _numbered(charter: Charter, seen: gaps.Seen) -> Charter:
    ordered = [one for group in TITLES for one in charter.lines if one.group == group]
    lines = tuple(one.model_copy(update={"number": n}) for n, one in enumerate(ordered, 1))
    pairs = gaps.paired(lines, seen)
    return charter.model_copy(update={"lines": lines, "pairs": pairs, "signature": ""})


async def reworded(
    charter: Charter, own: Mapping[str, Own], ask: Ask, seed: int = 0, seen: gaps.Seen | None = None
) -> Charter:
    """With the owner's own words for some lines. A line that is not there is added.

    The new lines are looked through like all others. What was open before may be settled now.
    """
    if not own:
        return charter
    seen = gaps.Seen() if seen is None else seen
    lines, mine_only = list(charter.lines), list[Line]()
    for old, mine in own.items():
        new = Line(
            group="yours",
            text=mine.text,
            example=mine.test,
            endless=bool(gaps.MOST.search(mine.text)),
            beyond=able.sign(mine.text),
        )
        place = next((n for n, one in enumerate(lines) if one.text == old), len(lines))
        lines[place : place + 1] = [new]
        lines = [
            one.model_copy(
                update={"follows": tuple(new.text if two == old else two for two in one.follows)}
            )
            for one in lines
        ]
        mine_only.append(new)
    await gaps.limits(mine_only, ask, seed)
    needs, replied = await able.beyond([one.text for one in mine_only], ask, seed)
    for n, one in enumerate(mine_only):
        now = one.model_copy(update={"beyond": needs.get(n, one.beyond if not replied else "")})
        lines = [now if two.text == one.text else two for two in lines]
    cases, lost = await gaps.cases(lines, ask, seed, seen)
    left = [one for one in charter.not_looked if not one.startswith("cases that ")]
    left += [*lost, *([] if replied else ["what the tool can't build yet, in your own lines"])]
    return _numbered(
        charter.model_copy(
            update={
                "lines": tuple(lines),
                "open_cases": tuple(cases),
                "not_looked": tuple(dict.fromkeys(left)),
            }
        ),
        seen,
    )


def open_to(line: Line, charter: Charter) -> list[Ours]:
    """The suggestions in this line that change a result, and that nobody asked about."""
    return [one for one in charter.ours if not one.small and one.question.id in line.places]


def mark(line: Line, charter: Charter) -> str:
    """Changes with every letter that the owner reads about this line, but not with its number."""
    ours = [one.model_dump() for one in open_to(line, charter)]
    said = [line.model_dump(exclude={"number"}), ours]
    return hashlib.sha256(json.dumps(said, ensure_ascii=False).encode()).hexdigest()[:16]


def undecided(charter: Charter) -> list[Line]:
    """Lines where another answer gives another result, and the owner has not said which."""
    return [
        one
        for one in charter.lines
        if one.group == "decide" and mark(one, charter) not in charter.kept
    ]


def why_not(charter: Charter) -> list[str]:
    """What keeps the charter from being signed."""
    never = charter.all_pairs - charter.pairs
    left = undecided(charter)
    return [
        *([f"Your decision is missing for {which(left)}."] if left else []),
        *charter.unsettled,
        *(
            f"The model gave no usable reply, so we did not look for: {one}."
            for one in charter.not_looked
        ),
        *([f"{never} of {charter.all_pairs} pairs of lines were not looked at."] if never else []),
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


def _from(place: str, by: Mapping[str, Statement]) -> str:
    """The whole sentence, and not only the part that was quoted: the rest may turn it around."""
    one, asked = by[place], place.startswith("Q")
    if not one.asked:
        return f'From your sentence {place}: "{one.words}"'
    if one.whose == "suggestion" and asked:
        return f'From our suggestion for question {place[1:]}: "{one.words}"'
    if one.whose == "suggestion":
        return f'From our suggestion. We did not ask you "{one.asked}": "{one.words}"'
    if not asked:
        return f'From what you decided here, about "{one.asked}": "{one.words}"'
    return f'From your answer to question {place[1:]}: "{one.words}"'


def which(some: Sequence[Line]) -> str:
    """Lines 4 to 7 and 9."""
    runs = list[list[int]]()
    for one in some:
        if runs and runs[-1][-1] == one.number - 1:
            runs[-1].append(one.number)
        else:
            runs.append([one.number])
    said = [f"{run[0]} to {run[-1]}" if len(run) > 2 else ", ".join(map(str, run)) for run in runs]
    return f"line{'s' * (len(some) > 1)} {', '.join(said)}"


def _overview(charter: Charter) -> list[str]:
    """Where the owner is needed most. It leaves no line out."""
    by = {
        group: [one for one in charter.lines if one.group == group and not one.beyond]
        for group in TITLES
    }
    never = {one.question.id for one in charter.ours}
    small = [one for one in by["ours"] if one.places & never]
    gave = [one for one in by["ours"] if one not in small]
    left = [one for one in undecided(charter) if not one.beyond]
    kept = [one for one in by["decide"] if one not in left]
    ours = [one for one in by["yours"] if one.added]
    unseen = [one for one in charter.lines if not one.example or one.endless]
    turned = [one for one in charter.lines if one.turned]
    look = f" Look closest at {which(ours)}, where we added words." if ours else ""
    rows = [
        (turned, "Perhaps the wrong way round", 'The model left out a "not" of yours.'),
        (left, "Please decide", "Another answer gives another result, and we never asked."),
        (kept, "You decided to keep", "We had suggested it."),
        (by["yours"], "Your words and choices", f"Do they say what you meant?{look}"),
        (by["promise"], "What the answers promise", "Do you want to rely on it?"),
        (gave, "You left it to us", 'You typed "any", or left us the details.'),
        (small, "Small things", "The model judged that no result depends on them. We never asked."),
        (by["always"], "Added by us", "It follows from your lines."),
        ([one for one in charter.lines if one.beyond], "Can't be built yet", "See above."),
    ]
    out = lines_of(f"WHERE YOU ARE NEEDED. It has {len(charter.lines)} lines, and all are below.")
    out.append("")
    for some, name, why in rows:
        if some:
            out += lines_of(f"{name}: {which(some)}. {why}", "  - ")
    if unseen:
        out += lines_of(f"Not checked: {which(unseen)}. Nothing would show that it is met.", "  - ")
    if charter.all_pairs:
        out.append("")
        out += lines_of(
            f"We looked at {charter.pairs} of {charter.all_pairs} pairs of lines together, for "
            "cases that nobody has decided."
        )
    return [*out, ""]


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
    if cant := [one for one in charter.lines if one.beyond]:
        which = ", ".join(str(one.number) for one in cant)
        lines += ["THE TOOL CAN'T BUILD ALL OF THIS YET", ""]
        lines += lines_of(
            f"It is about line{'s' * (len(cant) > 1)} {which}. {able.TODAY} You can sign, but "
            "nothing is built from this charter as long as they are in it.",
            "  - ",
        )
        lines.append("")
    if charter.open_cases:
        lines += ["NOTHING SAYS WHAT HAPPENS HERE", ""]
        for case in charter.open_cases:
            lines += lines_of(case, "  - ")
        lines += lines_of(
            'If you sign it like this, the program could do anything then. Type "add" to write a '
            "line about it.",
            "  ",
        )
        lines.append("")
    lines += _overview(charter) if charter.lines else []
    never = {one.question.id: one for one in charter.ours}
    for group, title in TITLES.items():
        some = [one for one in charter.lines if one.group == group]
        if not some:
            continue
        left = undecided(charter) if group == "decide" else []
        lines += [title if left or group != "decide" else DECIDED, ""]
        if left:
            lines += lines_of(
                f'Type "keep {left[0].number}" to take line {left[0].number} as it stands, or '
                f'"decide {left[0].number}" to choose something else. You can sign once each of '
                "them is decided."
            )
            lines.append("")
        for one in some:
            lines += lines_of(one.text, f"{one.number:>3}. ")
            if group == "decide":
                lines.append(
                    f"     {'NOT DECIDED YET.' if one in left else 'You decided: keep it.'}"
                )
            for place in dict.fromkeys(quote.source for quote in one.sources):
                lines += lines_of(_from(place, by), "     ", "       ")
                if mine := never.get(place):
                    if not mine.small:
                        lines += lines_of(f"Why we took it: {mine.reason}", "     ", "       ")
                    others = " Or: ".join(mine.others)
                    lines += lines_of(f"You could choose instead: {others}", "     ", "       ")
            if one.follows:
                on = [str(two.number) for two in charter.lines if two.text in one.follows]
                rests = f"It follows from line{'s' * (len(on) > 1)} {', '.join(on)}."
                lines += lines_of(rests, "     ", "       ")
            elif not one.sources:
                lines.append("     In your own words, written into the charter.")
            if one.turned:
                text = (
                    f'TAKE CARE: your sentence says "{one.turned}", and the model left that out '
                    "when it quoted you. Does this line still say what you mean?"
                )
                lines += lines_of(text, "     ", "       ")
            if one.added:
                words = ", ".join(f'"{word}"' for word in one.added)
                lines += lines_of(f"ADDED BY US, you never said it: {words}", "     ", "       ")
            if one.beyond:
                text = f"THE TOOL CAN'T BUILD THIS YET: it needs {able.CANT[one.beyond]}."
                lines += lines_of(text, "     ", "       ")
            elif doubt := able.doubt(one.text, one.beyond):
                lines += lines_of(doubt, "     ", "       ")
            if one.limit:
                lines += lines_of(
                    f"WE ADD HOW FAR THIS HOLDS: {one.limit.within} Beyond that: "
                    f"{one.limit.beyond} We test it like this: {one.limit.test}",
                    "     ",
                    "       ",
                )
            if one.endless:
                text = (
                    "NOT CHECKED: it promises the most or the least, and we can't say up to what "
                    "size that surely holds."
                )
                lines += lines_of(text, "     ", "       ")
            if one.example:
                lines += lines_of(f"You see it like this: {one.example}", "     ", "       ")
            else:
                lines.append("     NOT CHECKED: we have no example that would show it.")
            if one.wrong:
                lines += lines_of(amounts.told(one.wrong), "     ", "       ")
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
