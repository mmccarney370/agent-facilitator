"""An idea as the owner wrote it, cut into numbered sentences.

All that is asked or drafted later names the sentence that it comes from, so that the owner can
see what is their own word and what is not.

Many people type without capital letters, full stops or both. So a sentence also ends at a full
stop before a small letter, and at the end of a line, unless the line clearly goes on. Where that
is in doubt, the words stay together: one long sentence is only clumsy, but half of one can say the
opposite.

A quote has to be whole words of one sentence. The owner is always shown the whole sentence. If the
quote leaves out the "not", "never" or "no" that its words stand under, it says so: "want a
password", from "I don't want a password", is without the "don't".
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from itertools import pairwise
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

LONGEST = 30_000  # Characters. A longer document is read section by section, by the intake.

_BULLET = re.compile(
    r"\s*(?:(?:[-*•\u2013\u2014]|\d{1,3}[.)]|#{1,6})\s+"
    r"|(?:[-•\u2013\u2014]|\d{1,3}[.)])(?=[^\W\d]))"  # "-cards", without the space.
)
_CLOSE = r"[\"'\u201d\u2019)\]]*"
# Who or what a new statement is about. "the" and "a" also stand in the middle of one.
_WHO = (
    r"(?:i|we|you|they|he|she|it|there|every(?:body|one)|some(?:body|one)|any(?:body|one)|nobody"
    r"|no one)"
)
_END = re.compile(
    rf"[.!?…]+{_CLOSE}\s+(?=\S)"
    rf"|(?<=[^\W\d]{{2}})(?:[!?]+(?=[^\W\d])|\.(?=(?:{_WHO}|the|and|but|also|no|please)\s))",
    re.IGNORECASE,
)
_SHORT = re.compile(r"(?:^|\W)(?:e\.g|i\.e|mr|mrs|ms|dr|vs|approx|[a-z])\.$", re.IGNORECASE)
# Before a small letter, these are no end either.
_GOES_ON = re.compile(r"(?:^|\W)(?:etc|incl|excl|max|min|ca|resp|st|jr|nr)\.$", re.IGNORECASE)


class Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


Whose = Literal["words", "choice", "suggestion"]


class Quote(Part):
    """Words of the owner's, and their place: a sentence such as "3", or a question such as "Q2"."""

    source: str
    words: str
    without: str = ""  # A word such as "not" that belongs to them and was left out.


class Statement(Part):
    """One thing that the owner said: a sentence of the idea, or an answer to a question."""

    source: str
    words: str
    whose: Whose = "words"
    asked: str = ""  # The question that it answers.
    replaced_by: str = ""  # A later answer that settled a contradiction may replace it.

    def told(self) -> str:
        """As the model sees it."""
        settled = f" [settled by their answer to {self.replaced_by}]" if self.replaced_by else ""
        if not self.asked:
            return self.words + settled
        ours = self.whose == "suggestion"
        how = "they left it to us, and we take" if ours else "they answered"
        return f'(we asked: "{self.asked}") {how}: {self.words}{settled}'


def plain(text: str) -> str:
    """Only letters and digits, so that a quote matches in spite of signs and line breaks."""
    return "".join(re.findall(r"\w+", text.casefold()))


def shown(text: str) -> str:
    """One line without control characters: a model's words must not steer the terminal."""
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


# Also without the sign, as many people type it. As `_words` gives them: in small letters.
_NOT = frozenset(
    "not never cannot cant dont doesnt didnt isnt arent wasnt werent wont wouldnt shouldnt couldnt "
    "mustnt neednt hasnt havent hadnt aint".split()
)
# Nobody ends a statement with one of these.
_OPEN = re.compile(
    r"(?:[,:;(/&+\u2013\u2014-]|\b(?:a|an|the|my|our|your|their|its|every|no|without|and|or|but|nor"
    r"|because|if|when|while|than|which|who|whose|whom|what|where|why|how|how m(?:uch|any)"
    r"|whether|until|unless|(?:so|such) that|of|to|for|from|with|into|between|per"
    r"|via|would|should|must|could|might|wants?|needs?|think|hope|guess|means|i|we|they|he|she))$",
    re.IGNORECASE,
)
# These may end one, such as "log in". It goes on if the next line does not begin a new one.
_HALF = re.compile(
    r"\b(?:in|on|at|by|as|about|like|is|are|was|were|be|has|have|had|do|does|did|will|can|may|this"
    r"|that|these|those|some|any|all|each|so|after|before|since)$",
    re.IGNORECASE,
)
# These carry on what stands before them.
_ON = re.compile(
    r"(?:[)\]&+/,;]|(?:nor|because|which|who|whose|whom|that|than|where|without|of|except|unless"
    r"|until|instead)\b)",
    re.IGNORECASE,
)
# So do these, unless somebody does something after them, as in "at the end it tells us".
_MAY = re.compile(
    r"(?:and|or|but|so|then|while|with|to|for|from|as|by|in|on|at|into|like)\b", re.IGNORECASE
)
_DOES = re.compile(rf"\b{_WHO}\s+\w", re.IGNORECASE)
_NEW = re.compile(
    rf"(?:{_WHO}|please|thanks?|thx|hi|hello|no|don['\u2019]?t|never|also|if|when"
    r"|(?:the|each|every|my|our)\s+\w+\s+(?:should|must|can|could|will|is|are|has|have|needs?))\b",
    re.IGNORECASE,
)
_IF = re.compile(r"(?:if|when|while|once|after|before|although|since|as)\b[^,]*$", re.IGNORECASE)
_PAGE = 60  # No program that wraps lines by itself makes them narrower.


def _carries_on(line: str) -> bool:
    return bool(_ON.match(line) or (_MAY.match(line) and not _DOES.search(line)))


def _wrapped(lines: Sequence[str]) -> bool:
    """Could a program have broken these lines? Then the next word never fits in the line before."""
    widest = max(map(len, lines))
    return widest >= _PAGE and all(
        len(one) + 1 + len(two.split()[0]) > widest for one, two in pairwise(lines)
    )


def _goes_on(before: str, line: str, lines: Sequence[str]) -> bool:
    """Is this line the rest of the sentence before it, which has no sign at its end?"""
    last = _words(before)[-2:]
    if _OPEN.search(before) or last[-1] in _NOT or _carries_on(line):
        return True
    signs = sum(len(re.findall(rf"[.!?]{_CLOSE}(?:\s|$)", one)) for one in lines)
    wrapped = _wrapped(lines)
    if _NEW.match(line) or _DOES.search(line):
        # "if somebody joins later" and then "they pay nothing" are one, but not if it already says
        # what happens then.
        half = (
            _IF.match(before)
            and len(_DOES.findall(before)) < 2
            and not re.match(r"if|when", line, re.IGNORECASE)
        )
        return bool(half) or (wrapped and (signs > 0 or len(lines) > 3))
    if _HALF.search(before) or (len(last) == 2 and last[0] in _NOT):  # "must not store", "names".
        return True
    # Whoever ends sentences with a sign would have done so here.
    without = sum(not re.search(rf"[.!?…]{_CLOSE}$", one) for one in lines[:-1])
    return wrapped or signs >= without or len(line.split()) == 1


def _paragraphs(text: str) -> list[str]:
    """What belongs together: a bullet, a heading, a sentence on a line of its own."""
    found: list[list[str]] = [[]]
    for raw in text.splitlines():
        bullet, line = _BULLET.match(raw), shown(raw)
        if bullet or not line:
            found.append([])
        if bullet:
            line = shown(raw[bullet.end() :])
        if line:
            found[-1].append(line)
        if raw.lstrip().startswith("#"):
            found.append([])
    whole = list[str]()
    for lines in found:
        if not lines:
            continue
        whole.append(lines[0])
        for line in lines[1:]:
            ended = re.search(rf"[.!?…]{_CLOSE}$", whole[-1])
            begun = [one.end() for one in _END.finditer(whole[-1])]
            if ended or _goes_on(whole[-1][begun[-1] if begun else 0 :], line, lines):
                whole[-1] += f" {line}"
            else:
                whole.append(line)
    return whole


def _same(piece: str, rest: str) -> bool:
    """Does the sentence go on although there is a sign? Such as in "no ads. or a login"."""
    if not rest[0].islower():
        return bool(re.match(r"n?or\b", rest, re.IGNORECASE)) and not _DOES.search(rest[:40])
    if re.search(r"\.\.$|…$", piece):
        begins = _NEW.match(rest) or (_MAY.match(rest) and _DOES.search(rest[:20]))
        return bool(_OPEN.search(piece.rstrip(".… "))) or not begins
    return bool(_GOES_ON.search(piece)) or _carries_on(re.split(r"[.!?]", rest)[0])


def sentences(text: str) -> tuple[Statement, ...]:
    """The idea, sentence by sentence. Sentence 1 is the first. No word is left out."""
    if not plain(text):
        raise ValueError("the idea is empty")
    if len(text) > LONGEST:
        raise ValueError(
            f"the idea has {len(text):,} characters, and at most {LONGEST:,} can be read at once"
        )
    found: list[str] = []
    for paragraph in _paragraphs(text):
        start = 0
        for end in _END.finditer(paragraph):
            piece = paragraph[start : end.end()].strip()
            if _SHORT.search(piece):
                continue  # "e.g. Ana" is no end of a sentence.
            if _same(piece, paragraph[end.end() :]):
                continue
            found.append(piece)
            start = end.end()
        found.append(paragraph[start:].strip())
    said = [one for one in found if plain(one)]
    return tuple(Statement(source=str(n), words=one) for n, one in enumerate(said, 1))


# --- Quotes. ---

_WORD = re.compile(r"\d+(?:[.,:]\d+)*\w*|\w+(?:['\u2019]\w+)*")
# These only turn around what comes after them.
_NO = _NOT | frozenset(
    "no none nobody nothing nowhere neither nor without avoid hate hates".split()
)
_AND = r"(?:and|but|so|or|then|because|if|when|while|although|though)"
_VERB = r"(?:should|must|can|could|will|would|may|is|are|was|has|have|had|needs?|wants?|\w+s)"
# Where a new statement begins inside of a sentence. A "not" before it says nothing about it.
_CLAUSE = re.compile(
    rf"[.;:!?()\u2013\u2014]\s|\s-\s|(?:,\s*(?:{_AND}\s+)*|\s{_AND}\s+)(?={_WHO}\b"
    rf"|(?:the|each|every|my|our|a|an|this|that)\s+(?:\w+\s+){{1,2}}?{_VERB}\b)",
    re.IGNORECASE,
)


# "Don't mail me but text me". In "nobody but me" it is another word.
_BUT = re.compile(r"(?<!body )(?<!thing )(?<!one )(?<!none )\bbut\b", re.IGNORECASE)


def _spans(text: str) -> list[tuple[str, int, int]]:
    """Each word as `plain` leaves it, and where it stands."""
    return [(plain(one[0]), one.start(), one.end()) for one in _WORD.finditer(text)]


def _words(text: str) -> list[str]:
    return [word for word, _, _ in _spans(text)]


def _places(words: str, text: str) -> list[tuple[int, int]]:
    """Where these words stand in the text, as whole words. Signs and capitals don't matter."""
    sought, spans, found = plain(words), _spans(text), []
    for n, (_, start, _) in enumerate(spans):
        said = ""
        for word, _, end in spans[n:]:
            said += word
            if said == sought:
                found.append((start, end))
            if len(said) >= len(sought):
                break
    return found


def holds(words: str, text: str) -> bool:
    """Are these whole words of the text, one after the other?"""
    return bool(plain(words)) and bool(_places(words, text))


def turned_by(text: str, start: int, end: int) -> str:
    """The word outside of this part that turns its meaning around, or nothing."""
    breaks = [one.end() for one in _CLAUSE.finditer(text)]
    breaks += [one.end() for one in _BUT.finditer(text)]
    left = max((one for one in breaks if one <= start), default=0)
    # A "not" that comes after "who" or "that" is about something else.
    breaks += [one.end() for one in re.finditer(r"\b(?:who|that|which)\b", text, re.I)]
    right = min((one for one in breaks if one >= end), default=len(text))
    before = [one for one in _spans(text) if left <= one[1] < start]
    after = [one for one in _spans(text) if end <= one[1] < right]
    follow = [*(word for word, _, _ in after[1:]), ""]
    for n, (word, a, b) in enumerate(before):
        follows = before[n + 1][0] if n + 1 < len(before) else ""
        if word in _NO and follows != "forget":  # "don't forget the sounds" asks for them.
            return text[a:b]
    return next(
        (
            text[a:b]
            for (word, a, b), then in zip(after, follow, strict=False)
            if word in _NOT and then not in ("even", "only", "just")
        ),
        "",
    )


def quoted(raw: Any, statements: Sequence[Statement]) -> Quote | None:
    """The quote, if these are really the owner's words, and in that numbered statement."""
    number, words = (raw.get("number"), raw.get("words")) if isinstance(raw, dict) else (None, None)
    if not isinstance(number, int) or not 1 <= number <= len(statements):
        return None
    if not isinstance(words, str) or len(plain(words)) < 2:
        return None
    one = statements[number - 1]
    if not (places := _places(words, one.words)):
        return None
    turned = [turned_by(one.words, *place) for place in places]
    return Quote(source=one.source, words=shown(words), without=turned[0] if all(turned) else "")


def left_out(quotes: Sequence[Quote]) -> str:
    """The "not" that is missing, unless another quote from the same sentence has it."""
    for one in quotes:
        others = [two for two in quotes if two.source == one.source and two is not one]
        if one.without and not any(holds(one.without, two.words) for two in others):
            return one.without
    return ""


def sides(about: Sequence[Quote], said: Sequence[Statement]) -> str:
    """The whole sentences that are quoted, so that nobody has to trust a part of one."""
    by = {one.source: one.words for one in said}
    places = list(dict.fromkeys(one.source for one in about))
    text = " / ".join(f'"{by[place]}"' for place in places)
    if len(places) == 1 < len(about) and not left_out(about):
        text += " Look at: " + " / ".join(f'"{one.words}"' for one in about)
    return text


def overlap(one: Quote, other: Quote) -> bool:
    a, b = plain(one.words), plain(other.words)
    return one.source == other.source and (a in b or b in a)
