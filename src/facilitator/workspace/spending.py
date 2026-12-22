"""A hard limit on money, for a model that is paid by use.

Before a request goes out, the most that it can cost is set aside. If that no longer fits, the
request is refused. Afterwards the real cost takes its place. If the real cost is not known, all of
it stays counted. What cannot be priced is refused, so a mistake here stops the work and does not
cost money.

The limit cannot see the account. If somebody buys credits there, or turns on automatic top-up, only
this limit holds. So it must never be set higher than the credits that are there.
"""

from __future__ import annotations

import fcntl
import json
import os
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from facilitator.workspace.exact import Refused, read

MILLION = 1_000_000
# Dollars for a million tokens: read anew, read from the cache, written by the model. From
# https://platform.claude.com/docs/en/about-claude/pricing on 22 December 2026. Haiku costs less
# than this for short requests.
PRICES: Mapping[str, tuple[float, float, float]] = {
    "claude-opus-5-6": (4, 0.20, 20),
    "claude-opus-5-5": (4, 0.20, 20),
    "claude-sonnet-5-6": (2, 0.10, 10),
    "claude-sonnet-5-5": (2, 0.10, 10),
    "claude-haiku-5-5": (0.50, 0.05, 2.50),
}
# What the provider adds to a request, and the most that one picture counts.
_ADDED, _PICTURE = 2_000, 10_000
_KNOWN = frozenset(
    {
        "context_management", "max_tokens", "messages", "metadata", "model", "output_config",
        "stop_sequences", "stream", "system", "temperature", "thinking", "tool_choice", "tools",
        "top_k", "top_p",
    }
)  # fmt: skip
_COUNTS = (
    "input_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "output_tokens",
)
# Words in the provider's refusals that mean there is no money left.
_NO_MONEY = ("credit balance", "spend limit", "usage limit", "billing")


class TooMuch(Refused):
    """By the safe guess it does not fit. The provider's own count may show that it does."""


class Later(Refused):
    """It may fit once the requests that are under way have come back."""


def _parts(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, list):
        for one in value:
            yield from _parts(one)


def _dearest(asked: Mapping[str, Any]) -> float:
    """What a new token costs at most, against reading it. Keeping it for an hour costs double."""
    parts = _parts([asked.get("messages"), asked.get("system"), asked.get("tools")])
    # Only the default is known to be five minutes.
    kept = [part["cache_control"] for part in parts if part.get("cache_control")]
    short = all(isinstance(one, dict) and one.get("ttl", "5m") == "5m" for one in kept)
    return 1.25 if short else 2


def most(asked: Mapping[str, Any], size: int, tokens: int | None = None) -> float:
    """The most that this request can cost.

    `size` is its length in bytes. No token is shorter than one byte, so that is a safe guess and a
    very high one. `tokens` is what the provider counted. It calls that an estimate, so some is
    added.
    """
    try:
        model, reply = asked["model"], asked["max_tokens"]
    except KeyError as exc:
        raise Refused(f"it has no {exc}, so its cost is not known") from exc
    if model not in PRICES:
        raise Refused(f"the price of {model} is not known")
    if type(reply) is not int or reply < 1:
        raise Refused("the longest reply is not a number")
    if unknown := sorted(set(asked) - _KNOWN):
        raise Refused(f"the cost of {', '.join(unknown)} is not known")
    if any(tool.get("type", "custom") != "custom" for tool in asked.get("tools") or []):
        raise Refused("a tool that the provider runs can cost extra")
    edits = (asked.get("context_management") or {}).get("edits") or []
    if any(not str(edit.get("type", "")).startswith("clear_") for edit in edits):
        raise Refused("a summary made by the provider costs extra")
    pictures = 0
    for part in _parts([asked.get("messages"), asked.get("system")]):
        kind = part.get("type")
        if kind == "document" or (
            kind == "image" and part.get("source", {}).get("type") != "base64"
        ):
            raise Refused("the size of an attached file is not known")
        pictures += kind == "image"
    new, _, out = PRICES[model]
    size += pictures * _PICTURE
    if tokens is not None:
        size = min(size, round(tokens * 1.1))
    return ((size + _ADDED) * new * _dearest(asked) + reply * out) / MILLION


def _cost(model: str, used: Mapping[str, Any], dearest: float) -> float | None:
    """The real cost, or None if it cannot be told."""
    if any(type(used.get(name, 0)) is not int for name in _COUNTS) or used.get("iterations"):
        return None
    if "input_tokens" not in used or "output_tokens" not in used:
        return None
    new, cached, out = PRICES[model]
    read, again, kept, wrote = (int(used.get(name, 0)) for name in _COUNTS)
    return (read * new + again * cached + kept * new * dearest + wrote * out) / MILLION


class Spending:
    """What has been spent of a limit. Kept on the disk, so that a new start does not forget it.

    The file belongs to one sum of money, for example the credits of one month. It is made once, on
    purpose, with `create`. If it is gone or empty later, nothing goes out.
    """

    def __init__(self, file: Path) -> None:
        self.file = file
        self.stopped = ""  # Why nothing more goes out.
        self._under_way = 0.0  # Set aside for requests of this program that are not back yet.
        try:
            with self._open() as kept:
                self.dollars = kept["limit"]
        except (OSError, ValueError, LookupError, TypeError) as exc:
            raise ValueError(f"{file} does not say what has been spent: {exc}") from exc

    @classmethod
    def create(cls, file: Path, dollars: float) -> Spending:
        """A new sum of money. Fails if there is already a file, so that none is ever forgotten."""
        if not 0 < dollars < 100_000:
            raise ValueError("the limit has to be a sum of money above 0")
        file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as new:
            new.write(json.dumps({"limit": float(dollars), "spent": 0.0}))
        return cls(file)

    @contextmanager
    def _open(self) -> Iterator[dict[str, float]]:
        """The sum so far. Locked, because several runs can share one limit."""
        with os.fdopen(os.open(self.file, os.O_RDWR), "r+") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            text = file.read()
            read = json.loads(text)
            kept = {name: float(read[name]) for name in ("limit", "spent")}
            if not (kept["spent"] >= 0 and 0 < kept["limit"] < 100_000):
                raise ValueError("these are no sums of money")
            before = kept["spent"]
            yield kept
            if kept["spent"] != before:
                # Never empty in between: the new text is as long as the old one or longer.
                file.seek(0)
                file.write(json.dumps(kept).ljust(len(text)))
                file.flush()
                os.fsync(file.fileno())

    @property
    def spent(self) -> float:
        with self._open() as kept:
            return kept["spent"]

    def ask(self, body: bytes, tokens: int | None = None) -> Reply:
        """Set the most aside that this request can cost, or refuse it."""
        if self.stopped:
            raise Refused(self.stopped)
        asked = read(body)
        cost = most(asked, len(body), tokens)
        try:
            with self._open() as kept:
                over = kept["spent"] + cost - kept["limit"]
                if over > 0:
                    text = (
                        f"the limit of ${kept['limit']:.2f} is reached: ${kept['spent']:.2f} is "
                        f"spent, and the next request could cost up to ${cost:.2f}"
                    )
                    if tokens is None:
                        raise TooMuch(text)
                    if over <= self._under_way:
                        raise Later(text)
                    raise self.stop(text)
                kept["spent"] += cost
        except (OSError, ValueError, LookupError, TypeError) as exc:
            raise self.stop(f"{self.file} does not say any more what has been spent") from exc
        self._under_way += cost
        return Reply(self, asked["model"], cost, _dearest(asked))

    def stop(self, why: str) -> Refused:
        self.stopped = self.stopped or why
        return Refused(why)

    def _instead(self, aside: float, cost: float) -> None:
        try:
            with self._open() as kept:
                kept["spent"] = max(0.0, kept["spent"] - aside + cost)
        except (OSError, ValueError, LookupError, TypeError):
            self.stop(f"{self.file} does not say any more what has been spent")


@dataclass
class Reply:
    """Reads along with one reply to learn what it cost."""

    spending: Spending
    model: str
    aside: float
    dearest: float
    _text: bytearray = field(default_factory=bytearray, init=False)
    _back: bool = field(default=False, init=False)

    def back(self) -> None:
        """The request is over, however it went. What is not known to be cheaper stays counted."""
        if not self._back:
            self._back = True
            self.spending._under_way -= self.aside

    def see(self, chunk: bytes) -> None:
        self._text += chunk

    def done(self, status: int) -> None:
        """The whole reply is there. If this is never called, what was set aside stays counted."""
        text = self._text.decode(errors="replace")
        if status >= 400:
            if 400 <= status < 500:  # Refused by the provider, so not paid.
                self.spending._instead(self.aside, 0)
            no_money = any(word in text.lower() for word in _NO_MONEY)
            if status == 402 or (status < 500 and no_money):
                self.spending.stopped = "the provider says that there is no money left"
            return
        used: dict[str, Any] = {}
        lines = [line[5:] for line in text.splitlines() if line.startswith("data:")] or [text]
        ended = len(lines) == 1
        for line in lines:
            try:
                event = json.loads(line)
            except ValueError:
                return
            if not isinstance(event, dict):
                return
            ended = ended or event.get("type") == "message_stop"
            for found in (event.get("usage"), (event.get("message") or {}).get("usage")):
                for name, value in (found or {}).items():
                    old = used.get(name)
                    if isinstance(value, int) and isinstance(old, int):
                        value = max(value, old)
                    used[name] = value
        cost = _cost(self.model, used, self.dearest)
        if ended and cost is not None:
            self.spending._instead(self.aside, cost)
