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
# Writing to the cache for an hour costs twice as much as reading anew. Nothing costs more.
_DEAREST = 2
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


class Refused(Exception):
    """The request must not go out. The text says why."""


def _parts(value: Any) -> Iterator[dict[str, Any]]:
    if isinstance(value, dict):
        yield value
        value = list(value.values())
    if isinstance(value, list):
        for one in value:
            yield from _parts(one)


def most(body: bytes) -> tuple[str, float]:
    """The model, and the most that this request can cost. No token is shorter than one byte."""
    try:
        asked = json.loads(body)
        model, reply = asked["model"], asked["max_tokens"]
    except (ValueError, KeyError, TypeError) as exc:
        raise Refused("the request cannot be read, so its cost is not known") from exc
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
    for part in _parts([asked["messages"], asked.get("system")]):
        kind = part.get("type")
        if kind == "document" or (
            kind == "image" and part.get("source", {}).get("type") != "base64"
        ):
            raise Refused("the size of an attached file is not known")
        pictures += kind == "image"
    new, _, out = PRICES[model]
    size = len(body) + _ADDED + pictures * _PICTURE
    return model, (size * new * _DEAREST + reply * out) / MILLION


def _cost(model: str, used: Mapping[str, Any]) -> float | None:
    """The real cost, or None if it cannot be told."""
    if any(type(used.get(name, 0)) is not int for name in _COUNTS) or used.get("iterations"):
        return None
    if "input_tokens" not in used or "output_tokens" not in used:
        return None
    new, cached, out = PRICES[model]
    read, again, kept, wrote = (int(used.get(name, 0)) for name in _COUNTS)
    return (read * new + again * cached + kept * new * _DEAREST + wrote * out) / MILLION


@dataclass
class Spending:
    """What has been spent of a limit. Kept on the disk, so that a new start does not forget it.

    `file` belongs to one sum of money, for example the credits of one month.
    """

    file: Path
    dollars: float
    stopped: str = field(default="", init=False)  # Why nothing more goes out.

    def __post_init__(self) -> None:
        if not 0 < self.dollars < 100_000:
            raise ValueError("the limit has to be a sum of money above 0")
        with self._open():
            pass  # A file that cannot be read stops the start. It must not mean "nothing spent".

    @contextmanager
    def _open(self) -> Iterator[dict[str, float]]:
        """The sum so far. Locked, because several runs can share one limit."""
        self.file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        with os.fdopen(os.open(self.file, os.O_RDWR | os.O_CREAT, 0o600), "r+") as file:
            fcntl.flock(file, fcntl.LOCK_EX)
            text = file.read()
            kept = {"spent": float(json.loads(text)["spent"])} if text else {"spent": 0.0}
            if not kept["spent"] >= 0:
                raise ValueError(f"{self.file} does not hold a sum of money")
            before = kept["spent"]
            yield kept
            if kept["spent"] != before or not text:
                # Never empty in between: the new text is as long as the old one or longer.
                file.seek(0)
                file.write(json.dumps({"spent": round(kept["spent"], 6)}).ljust(len(text)))
                file.flush()
                os.fsync(file.fileno())

    @property
    def spent(self) -> float:
        with self._open() as kept:
            return kept["spent"]

    def ask(self, body: bytes) -> Reply:
        """Set the most aside that this request can cost, or refuse it."""
        if self.stopped:
            raise Refused(self.stopped)
        model, cost = most(body)
        with self._open() as kept:
            if kept["spent"] + cost > self.dollars:
                self.stopped = (
                    f"the limit of ${self.dollars:.2f} is reached: ${kept['spent']:.2f} is spent, "
                    f"and the next request could cost up to ${cost:.2f}"
                )
                raise Refused(self.stopped)
            kept["spent"] += cost
        return Reply(self, model, cost)

    def _instead(self, aside: float, cost: float) -> None:
        with self._open() as kept:
            kept["spent"] = max(0.0, kept["spent"] - aside + cost)


@dataclass
class Reply:
    """Reads along with one reply to learn what it cost."""

    spending: Spending
    model: str
    aside: float
    _text: bytearray = field(default_factory=bytearray, init=False)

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
        cost = _cost(self.model, used)
        if ended and cost is not None:
            self.spending._instead(self.aside, cost)
