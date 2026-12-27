"""What the owner has to read of the questions, and what is behind "Show details".

On the screen a question has only its text, short answers and one sentence with the reason, and one
more if the owner loses something. All the rest is one word or one click away: `details` holds the
whole text that `answers.py` writes, so nothing can get lost between the two. These
things are never only in the details:

- that the tool can't build an answer yet, in a few words next to that answer,
- that an answer gives up something that the owner wrote,
- what else the owner would lose with our suggestion, or has to do or watch out for because of it,
- numbers that don't come out, and a "not" that the model left out,
- among what we did not ask: contradictions, suggestions that take something away, and what could
  not be looked for. How much else there is stands below, with numbers.

The owner's own sentence is shown if the question is about a contradiction, or points back at it.
An answer is never cut in the middle. Only its example can move to the details, and "..." says so.
What the owner signs is not shown here: the charter, the steps and the tests are always in full.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from html import escape

from facilitator.planner import able, answers
from facilitator.planner.idea import Part, Statement, left_out, sides
from facilitator.planner.questions import FIRST, HEADING, SETTLES, Batch, Question
from facilitator.planner.talk import ALL, DETAILS, LEAVE, LETTERS, Said, opens, suggestion

AIM = 15  # Words of an answer. A longer one is still shown, without its example.
QUOTED = 12  # Words of the owner's sentence, where only the place has to be clear.
_EXAMPLE = re.compile(r"\s*(?:\((?:for )?example\b[^()]*\)|\b(?:for )?example: .*)\s*$", re.I)
_END = re.compile(r"(?<=[.!?])(?P<quote>[\"')]*)\s+(?=[\"'(]*[A-Z])")
# A sentence with one of these may say what somebody loses. It is shown, also if it says none.
_LOSES = re.compile(
    r"\b(?:but|though|although|however|yet|still|except|instead|less|fewer|worse|slower|longer"
    r"|los(?:e|es|ing|t|s)|giv(?:e|es|en|ing) up|gone|miss(?:es|ing|ed)?|without|cannot|can't)\b"
    r"|\bno longer\b",
    re.IGNORECASE,
)
_CARE = re.compile(
    r"\b(?:if|unless|until|only|once|when|while|have to|has to|had to|must|needs?|keep|take|not|no"
    r"|never|nobody|nothing|none|every time|each time|careful\w*|risk\w*|costs?)\b|n't\b",
    re.IGNORECASE,
)
# Words that only make sense next to the sentence that they point at.
_BACK = re.compile(
    r"\b(?:this|these|those)\b|^(?:\W*\w+){0,2}\W*\bthat\b"
    r"|\byou (?:wrote|said|say|mention\w*)\b|\byour (?:sentence|words)\b",
    re.IGNORECASE,
)


class Choice(Part):
    letter: str
    text: str
    marks: tuple[str, ...] = ()  # A few words each, right next to the answer.
    more: bool = False  # Its example is in the details.


class Asked(Part):
    """One question as it stands on the screen."""

    id: str
    before: tuple[str, ...] = ()
    text: str
    choices: tuple[Choice, ...]
    after: tuple[str, ...]  # What we suggest, and what to take care of.
    details: str


class Screen(Part):
    head: tuple[str, ...]
    asked: tuple[Asked, ...]
    small: int = 0  # How many of them, at the end, are details that can be left to us.
    know: tuple[str, ...] = ()  # Of what we did not ask, what the owner has to know.
    hidden: str = ""  # What else there is, with numbers.
    details: str = ""


def words(text: str) -> int:
    """How much there is to read."""
    return sum(any(sign.isalnum() for sign in word) for word in text.split())


def _short(text: str) -> tuple[str, bool]:
    """An answer without its example, if it is too long with it."""
    cut = _EXAMPLE.sub("", text)
    if words(text) <= AIM or not cut or cut == text:
        return text, False
    return cut, True


def _sentences(text: str) -> list[str]:
    return _END.sub(lambda found: f"{found['quote']}\n", text.strip()).split("\n")


def _loses(reason: str) -> list[str]:
    """What comes after the reason itself and says that something is lost."""
    return [one for one in _sentences(reason)[1:] if _LOSES.search(one)]


def reason(text: str) -> str:
    """The first sentence, and each one that may say what the owner loses or has to watch out for.
    When in doubt it is shown: a hidden loss is worse than a sentence too many."""
    first, *others = _sentences(text)
    return " ".join([first, *(one for one in others if _LOSES.search(one) or _CARE.search(one))])


def _begin(text: str) -> str:
    some = text.split()
    return text if len(some) <= QUOTED else " ".join(some[:QUOTED]) + " ..."


def _marks(one: Question, option: int, best: int) -> tuple[str, ...]:
    marks = []
    text = one.options[option - 1]
    needs = next((row.needs for row in one.beyond if row.what == str(option)), "")
    if needs or able.sign(text):
        sure = "can't be built yet" if needs and able.sign(text) else "perhaps can't be built yet"
        marks.append(f"{sure}, as it {able.FEW[needs or able.sign(text)]}")
    marks += [
        f'gives up {"a part of " * row.part}"{row.quote.words}"'
        for row in one.losses
        if row.option == option != best
    ]
    return tuple(marks)


def _before(
    one: Question, by: Mapping[str, Statement], said: Mapping[str, Said] | None
) -> list[str]:
    lines = []
    if one.only_if and said is None:
        after = answers.letters(one.only_if.options)
        lines.append(f"Only if you answer {after} to {answers.number(one.only_if.question)}.")
    turned = left_out(one.about)
    if one.kind in SETTLES or turned or _BACK.search(one.text):
        if one.kind in SETTLES:
            lines.append(f"{HEADING[one.kind]}:")
        for place in dict.fromkeys(quote.source for quote in one.about):
            lines.append(f'{answers.source(by[place])}"{by[place].words}"')
    if turned:
        lines.append(f'Take care: the model left out your "{turned}". Does the question still fit?')
    return lines


def asked(
    one: Question, before: Sequence[Statement], said: Mapping[str, Said] | None = None
) -> Asked:
    """`said` holds the answers so far. Then only the suggestion that holds now is shown."""
    best = suggestion(one, said or {})
    mine = best.option if best else 0
    choices = []
    for n, option in enumerate(one.options, 1):
        text, more = _short(option)
        marks = _marks(one, n, mine)
        choices.append(Choice(letter=LETTERS[n - 1], text=text, marks=marks, more=more))
    if best is None:
        after = [f"We suggest nothing here. {reason(one.reason)}"]
    else:
        start = f"After your answer to {answers.number(best.because_of)}, we now suggest"
        start = start if best.because_of else "We suggest"
        after = [f"{start} {LETTERS[mine - 1]}. {reason(best.reason)}"]
    for other in one.instead if said is None else ():
        given = f"If you answer {answers.letters(other.options)} to "
        we = f"we suggest {LETTERS[other.suggested - 1]}."
        after.append(
            " ".join([f"{given}{answers.number(other.question)}, {we}", *_loses(other.reason)])
        )
    after += [
        f"Take care: {LETTERS[mine - 1]} gives up {'a part of ' * row.part}what you wrote: "
        f'"{row.quote.words}".'
        for row in one.losses
        if row.option == mine
    ]
    if one.wrong:
        after.append(f"Take care: numbers here don't come out: {'; '.join(one.wrong)}.")
    by = {statement.source: statement for statement in before}
    return Asked(
        id=one.id, before=tuple(_before(one, by, said)), text=one.text, choices=tuple(choices),
        after=tuple(after), details="\n".join(answers.shown_question(one, before, said)).strip(),
    )  # fmt: skip


HOW = (
    'Type a letter or your own words. "any" leaves it to us, "later" leaves it open, '
    f'"{DETAILS}" shows more. Pressing Enter is never a yes.'
)


def _head(batch: Batch, many: int) -> list[str]:
    count = f"{many} question{'s' * (many != 1)}"
    if batch.second:
        return [f"A second and last batch: {count}. Your answers bring {'them' if many != 1 else 'it'} up."]  # noqa: E501  # fmt: skip
    if not many:
        none = "No question so far." if batch.more else "We have no question."
        return [none if batch.more else f"{none} That does not prove that nothing is open."]
    lines = [f"{count}{' so far' * bool(batch.more)}. {HOW}"]
    if batch.too_early:
        lines.append("Your idea is still very open. So these are only the basics, and more follow.")
    return lines


def _own_words(batch: Batch) -> list[str]:
    """Where the idea itself needs something that can't be built yet."""
    needs = {one.what: one.needs for one in batch.beyond}
    lines = []
    for one in (one for one in batch.said if not one.asked and not batch.second):
        found, by_word = needs.get(one.source, ""), able.sign(one.words)
        if found or by_word:
            start = "We can't" if found and by_word else "Perhaps we can't"
            few = able.FEW[found or by_word]
            lines.append(f'{start} build this yet, as it {few}: "{_begin(one.words)}"')
    return lines


def _know(batch: Batch) -> tuple[list[str], str]:
    """What the owner has to know of what was not asked, and how much else there is."""
    lines, by = [], {one.id: one for one in (*batch.questions, *batch.later, *batch.waiting)}
    for thing in batch.not_looked:
        lines.append(f"We could not look for this: {thing}.")
    for pair in batch.no_case:
        both = " / ".join(f'"{quote.words}"' for quote in pair)
        lines.append(f"Perhaps these don't fit together: {both}")
    for wait in batch.waiting:
        both = sides(wait.about, batch.said)
        then = "You can't sign before it is settled." if batch.second else "We ask it next."
        lines.append(f"These can't both hold: {both} {then}")
    for clash in batch.unfit:
        which = " and ".join(
            answers.number(id) if id.startswith("Q") else f'"{by[id].text}"'
            for id in clash.questions
        )
        lines.append(f"Our suggestions don't fit together: {which}.")
    quiet = 0
    for left in batch.later:
        best = suggestion(left, {})
        if best is None:
            continue
        lost = [row for row in left.losses if row.option == best.option]
        marks = _marks(left, best.option, best.option)
        if not lost and not marks and not left.wrong and not _loses(best.reason):
            quiet += 1
            continue
        care = [f'It gives up {"a part of " * row.part}"{row.quote.words}".' for row in lost]
        care += [f"It {mark}." for mark in marks]
        care += _loses(best.reason)
        care += [f"Numbers in it don't come out: {'; '.join(left.wrong)}."] * bool(left.wrong)
        option = left.options[best.option - 1]
        lines.append(f"{left.text} Without asking, we would take: {option} {' '.join(care)}")
    lines += [f"Still open, without a good question: {thing}." for thing in batch.still_open]
    more = {
        "that we would decide, and that you see again in the charter": quiet,
        "that you have answered already": len(batch.answered) + len(batch.folded),
        "that we threw out": len(batch.thrown_out),
    }
    rest = ", ".join(f"{many} {what}" for what, many in more.items() if many)
    return lines, f"Also in the details: {rest}." if rest else ""


def screen(batch: Batch, seen: int = 0) -> Screen:
    """The first `seen` questions are left out, because the owner has them already."""
    some = batch.questions[seen:]
    if seen:
        many = f"{len(some)} more question{'s' * (len(some) != 1)}" if some else "No more questions"
        head = [f"We have looked at the rest: {many}."]
    else:
        head = [*_head(batch, len(some)), *_own_words(batch)]
    if batch.more:
        know, hidden = [f"We could not look for this: {thing}." for thing in batch.not_looked], ""
        head.append(f"We are still looking. More may follow, at most {FIRST} in all.")
    else:
        know, hidden = _know(batch)
    return Screen(
        head=(*filter(None, [" ".join(answers.banner(batch.model, "the page")).strip()]), *head),
        asked=tuple(asked(one, batch.said) for one in some),
        small=sum(one.detail for one in some),
        know=tuple(know), hidden=hidden, details=answers.page(batch).strip(),
    )  # fmt: skip


NOT_ASKED = "What we did not ask"


def small(many: int) -> str:
    which = "The last one is a detail" if many == 1 else f"The last {many} are details"
    return f'{which}. Type "{LEAVE}", and they stand in the charter as our suggestions.'


def question_text(one: Asked) -> list[str]:
    lines = [line for text in one.before for line in answers.lines_of(text, "   ")]
    lines += [""] * bool(lines)
    lines += [*answers.lines_of(one.text, f"{one.id[1:]}. "), ""]
    for choice in one.choices:
        marks = "".join(f" [{mark}]" for mark in choice.marks)
        text = f"{choice.text}{' ...' * choice.more}{marks}"
        lines += answers.lines_of(text, f"     {choice.letter}) ")
    lines.append("")
    for text in one.after:
        lines += answers.lines_of(text, "   ")
    return [*lines, ""]


def around(shown: Screen) -> tuple[list[str], list[str]]:
    """What stands above the questions, and what stands below them."""
    above = [line for text in shown.head for line in (*answers.lines_of(text), "")]
    below = [line for text in shown.know for line in answers.lines_of(text, "  - ")]
    if shown.hidden:
        below += answers.lines_of(shown.hidden, "  - ")
    return above, [f"{NOT_ASKED}:", "", *below, ""] if below else []


def as_text(shown: Screen) -> str:
    """All that the owner has to read before they can answer every question."""
    lines, below = around(shown)
    for n, one in enumerate(shown.asked):
        if shown.small and n == len(shown.asked) - shown.small:
            lines += [*answers.lines_of(small(shown.small)), ""]
        lines += question_text(one)
    return "\n".join(line.rstrip() for line in (*lines, *below)).strip() + "\n"


STYLE = (
    "body{margin:0;background:#fff;color:#1a1a1a;font:1rem/1.5 system-ui,sans-serif}"
    "main{max-width:42rem;margin:0 auto;padding:1rem}h1{font-size:1.3rem}h2{font-size:1.05rem;"
    "margin:0 0 .5rem}section{border-top:1px solid #ddd;padding:1rem 0}p{margin:.4rem 0}"
    "ol{list-style:none;margin:.4rem 0;padding:0}li{margin:.25rem 0;padding-left:1.6rem;"
    "text-indent:-1.6rem}mark{background:#fff3cd;padding:0 .25rem}summary{color:#555;"
    "cursor:pointer}pre{font:.85rem/1.45 ui-monospace,monospace;white-space:pre-wrap;"
    "overflow-wrap:anywhere;background:#f6f6f6;padding:.6rem}"
)


def _hidden(details: str) -> str:
    return f"<details><summary>Show details</summary><pre>{escape(details)}</pre></details>"


def as_html(shown: Screen, title: str) -> str:
    """The same as a page. "Show details" opens in place, and works without a script."""
    parts = [f"<h1>{escape(title)}</h1>", *(f"<p>{escape(text)}</p>" for text in shown.head)]
    for n, one in enumerate(shown.asked):
        if shown.small and n == len(shown.asked) - shown.small:
            parts.append(f"<p>{escape(small(shown.small))}</p>")
        rows = "".join(
            f"<li>{choice.letter}) {escape(choice.text)}{' ...' * choice.more}"
            + "".join(f" <mark>{escape(mark)}</mark>" for mark in choice.marks)
            + "</li>"
            for choice in one.choices
        )
        parts.append(
            "<section>"
            + "".join(f"<p>{escape(text)}</p>" for text in one.before)
            + f"<h2>{one.id[1:]}. {escape(one.text)}</h2><ol>{rows}</ol>"
            + "".join(f"<p>{escape(text)}</p>" for text in one.after)
            + f"{_hidden(one.details)}</section>"
        )
    below = "".join(f"<p>{escape(text)}</p>" for text in (*shown.know, shown.hidden) if text)
    parts.append(f"<section><h2>{NOT_ASKED}</h2>{below}{_hidden(shown.details)}</section>")
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title><style>{STYLE}</style></head>"
        f"<body><main>{''.join(parts)}</main></body></html>\n"
    )


def opened(typed: str, one: Question, batch: Batch, said: Mapping[str, Said]) -> str:
    """The details, if that is what the owner typed at a question. It is no answer."""
    what = opens(typed)
    if what == ALL:
        return answers.page(batch)
    return "\n".join(answers.shown_question(one, batch.said, said)) if what else ""
