"""Everything that was decided on a project, in order, so that nothing can go missing unnoticed.

Each entry holds the digest of the one before it. An entry that was changed, removed or moved breaks
the chain from there on. Entries cut off at the end leave the chain whole, so the newest digest has
to be kept somewhere else too, such as in each commit. Someone who can write to every one of those
places can still rewrite the past.

The history can hold a model's raw answers, and with them anything the model was shown. It stays on
this machine, readable by the owner only.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
from collections.abc import Collection
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal, NamedTuple

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from facilitator.core.record import Decision, Tried
from facilitator.policy.proposal import Answered
from facilitator.verify.reviewer import Ask

START = "0" * 64


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class OwnerSaid(_Part):
    kind: Literal["owner"] = "owner"
    decision: Decision
    reason: str = ""


class TryEnded(_Part):
    """A try that the owner asked for ended, and the unproven commit stayed."""

    kind: Literal["tried"] = "tried"
    tried: Tried
    ended: str


class Answer(_Part):
    """One question to a model, with its answer exactly as given."""

    kind: Literal["answer"] = "answer"
    purpose: str
    model: str
    settings: dict[str, Any]
    prompt: str
    seed: int
    answer: Any = None
    error: str = ""  # Why there was no answer. Failed calls are kept too.
    seconds: float = 0


class Choice(_Part):
    """What the coordinator chose to do next, and everything it had to go on."""

    kind: Literal["choice"] = "choice"
    state: dict[str, Any]  # As it was shown to whoever chose.
    options: tuple[str, ...]
    chose: str
    by: str  # "rules", or the model.
    reasons: tuple[str, ...] = ()
    answers: tuple[int, ...] = ()  # The entries with the answers it rests on.
    acted: bool = True  # False in shadow mode, where the choice changed nothing.


class Outcome(_Part):
    """How a choice turned out. It comes later, so it is an entry of its own."""

    kind: Literal["outcome"] = "outcome"
    of: int  # The entry of the choice.
    ended: str
    failed: bool
    confirmed_by: str  # "owner", "full pass" or another source. Never the one who chose.
    before: dict[str, str] = {}  # The checks before and after.
    after: dict[str, str] = {}
    seconds: float = 0
    tokens: int = 0


class ModeSet(_Part):
    """What a build of this project may use, each time that this changed. The entry has the time."""

    kind: Literal["mode"] = "mode"
    old: str  # Empty the first time.
    new: str
    by: str  # The owner's own command, or that nobody knows.


Body = Annotated[
    OwnerSaid | Answered | TryEnded | Answer | Choice | Outcome | ModeSet,
    Field(discriminator="kind"),
]
_BODY: TypeAdapter[Body] = TypeAdapter(Body)


class Entry(_Part):
    number: int
    before: str  # The digest of the entry before this one.
    time: str
    body: Body


class Decided(NamedTuple):
    decisions: list[Decision]
    tries: list[Tried]
    until: str  # The digest of the last entry that was looked at.
    answered: list[Answered]  # What the owner said about proposals.


class Broken(Exception):
    """The history was changed, or a write was cut short. Only the owner can settle which."""


def _digest(line: str) -> str:
    return hashlib.sha256(line.encode()).hexdigest()


def _read(text: str) -> tuple[list[Entry], list[str]]:
    """The entries, and the digest after each one. The first digest is the start."""
    entries: list[Entry] = []
    digests = [START]
    lines = text.split("\n")
    if lines.pop():
        raise Broken("the last entry was cut short")
    for number, line in enumerate(lines, 1):
        try:
            entry = Entry.model_validate_json(line)
        except ValidationError as error:
            raise Broken(f"entry {number} cannot be read") from error
        if entry.number != number or entry.before != digests[-1]:
            raise Broken(f"entry {number} does not follow from the one before it")
        body = entry.body
        if isinstance(body, Outcome):
            of = entries[body.of - 1].body if 0 < body.of < number else None
            if not isinstance(of, Choice):
                raise Broken(f"entry {number} is the outcome of entry {body.of}, not a choice")
            if body.confirmed_by == of.by:
                raise Broken(f"entry {number} was confirmed by the one who chose")
        if isinstance(body, Choice) and not all(
            0 < n < number and isinstance(entries[n - 1].body, Answer) for n in body.answers
        ):
            raise Broken(f"entry {number} rests on an answer that is not there")
        entries.append(entry)
        digests.append(_digest(line))
    return entries, digests


class History:
    def __init__(self, path: Path) -> None:
        self._path = path

    def read(self, seen: Collection[str] = ()) -> list[Entry]:
        """All entries. `seen` are digests kept elsewhere, and each must still be there."""
        entries, digests = _read(self._path.read_text() if self._path.exists() else "")
        if missing := set(seen) - set(digests):
            raise Broken(f"entries are gone: nothing has the digest {min(missing)[:16]}")
        return entries

    def head(self) -> str:
        """The digest of the newest entry, to keep somewhere else."""
        return _read(self._path.read_text() if self._path.exists() else "")[1][-1]

    def add(self, body: Body) -> int:
        """Add one entry and give its number. It is on the disk when this returns."""
        self._path.parent.mkdir(parents=True, exist_ok=True)
        descriptor = os.open(self._path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(descriptor, "r+", encoding="utf-8", newline="") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            text = file.read()
            entries, digests = _read(text)
            now = datetime.now(UTC).isoformat(timespec="seconds")
            entry = Entry(number=len(entries) + 1, before=digests[-1], time=now, body=body)
            line = json.dumps(entry.model_dump(mode="json"), ensure_ascii=True)
            _read(f"{text}{line}\n")  # Never write what could not be read back.
            file.write(line + "\n")
            file.flush()
            os.fsync(file.fileno())
        return entry.number

    def decisions(self, seen: Collection[str] = (), until: str = "") -> Decided:
        """What the owner decided, and the tries that gave nothing better.

        Up to the entry with the digest `until`, or up to the newest.

        Also gives the digest of the last entry that was looked at.
        """
        entries, digests = _read(self._path.read_text() if self._path.exists() else "")
        until = until or digests[-1]
        if missing := {*seen, until} - set(digests):
            raise Broken(f"entries are gone: nothing has the digest {min(missing)[:16]}")
        taken = entries[: digests.index(until)]
        return Decided(
            [one.body.decision for one in taken if isinstance(one.body, OwnerSaid)],
            [one.body.tried for one in taken if isinstance(one.body, TryEnded)],
            until,
            [one.body for one in taken if isinstance(one.body, Answered)],
        )


def recorded(ask: Ask, history: History, purpose: str, model: str, settings: dict[str, Any]) -> Ask:
    """The same way to ask a model, with every question and answer kept, also the failed ones."""

    async def wrapped(prompt: str, schema: dict[str, Any], seed: int) -> dict[str, Any]:
        start = datetime.now(UTC)

        def keep(answer: Any = None, error: str = "") -> None:
            seconds = (datetime.now(UTC) - start).total_seconds()
            history.add(
                Answer(
                    purpose=purpose, model=model, settings=settings, prompt=prompt, seed=seed,
                    answer=answer, error=error, seconds=seconds,
                )
            )  # fmt: skip

        try:
            answer = await ask(prompt, schema, seed)
        except BaseException as error:
            keep(error=repr(error))
            raise
        keep(answer)
        return answer

    return wrapped
