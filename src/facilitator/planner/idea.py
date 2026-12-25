"""An idea as the owner wrote it, cut into numbered sentences.

All that is asked or drafted later names the sentence that it comes from, so that the owner can
see what is their own word and what is not.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

LONGEST = 30_000  # Characters. A longer document is read section by section, by the intake.

_BULLET = re.compile(r"\s*(?:[-*•]|\d{1,3}[.)]|#{1,6})\s+")
_END = re.compile(r"[.!?…]+[\"'\u201d\u2019)\]]*\s+(?=[\"'\u201c\u2018(\[]?[A-Z0-9\u00c0-\u00de])")
_SHORT = re.compile(r"(?:^|\W)(?:e\.g|i\.e|mr|mrs|ms|dr|vs|approx|[a-z])\.$", re.IGNORECASE)


class Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


Whose = Literal["words", "choice", "suggestion"]


class Quote(Part):
    """Words of the owner's, and their place: a sentence such as "3", or a question such as "Q2"."""

    source: str
    words: str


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


def _paragraphs(text: str) -> list[str]:
    """A bullet, a heading and a blank line each begin a new one. Wrapped lines are joined."""
    found: list[list[str]] = [[]]
    for line in text.splitlines():
        bullet = _BULLET.match(line)
        if bullet or not line.strip():
            found.append([])
        found[-1].append(line[bullet.end() :] if bullet else line)
        if line.lstrip().startswith("#"):
            found.append([])
    return [joined for lines in found if (joined := shown(" ".join(lines)))]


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
            found.append(piece)
            start = end.end()
        found.append(paragraph[start:].strip())
    said = [one for one in found if plain(one)]
    return tuple(Statement(source=str(n), words=one) for n, one in enumerate(said, 1))


def quoted(raw: Any, statements: Sequence[Statement]) -> Quote | None:
    """The quote, if these are really the owner's words, and in that numbered statement."""
    number, words = (raw.get("number"), raw.get("words")) if isinstance(raw, dict) else (None, None)
    if not isinstance(number, int) or not 1 <= number <= len(statements):
        return None
    if not isinstance(words, str) or len(plain(words)) < 2:
        return None
    one = statements[number - 1]
    if plain(words) not in plain(one.words):
        return None
    return Quote(source=one.source, words=shown(words))


def overlap(one: Quote, other: Quote) -> bool:
    a, b = plain(one.words), plain(other.words)
    return one.source == other.source and (a in b or b in a)
