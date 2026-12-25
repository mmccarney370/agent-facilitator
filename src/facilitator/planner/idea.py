"""An idea as the owner wrote it, cut into numbered sentences.

All that is asked or drafted later names the sentence that it comes from, so that the owner can
see what is their own word and what is not.
"""

from __future__ import annotations

import re

from pydantic import BaseModel, ConfigDict

LONGEST = 30_000  # Characters. A longer document is read section by section, by the intake.

_BULLET = re.compile(r"\s*(?:[-*•]|\d{1,3}[.)]|#{1,6})\s+")
_END = re.compile(r"[.!?…]+[\"'\u201d\u2019)\]]*\s+(?=[\"'\u201c\u2018(\[]?[A-Z0-9\u00c0-\u00de])")
_SHORT = re.compile(r"(?:^|\W)(?:e\.g|i\.e|mr|mrs|ms|dr|vs|approx|[a-z])\.$", re.IGNORECASE)


class Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Quote(Part):
    """Words of the owner's, and the number of the sentence that they are in."""

    sentence: int
    words: str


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


def sentences(text: str) -> tuple[str, ...]:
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
    return tuple(one for one in found if plain(one))


def real(quote: Quote, idea: tuple[str, ...]) -> bool:
    """Are these really the owner's words, and in that sentence?"""
    words = plain(quote.words)
    return (
        1 <= quote.sentence <= len(idea)
        and len(words) >= 2
        and words in plain(idea[quote.sentence - 1])
    )
