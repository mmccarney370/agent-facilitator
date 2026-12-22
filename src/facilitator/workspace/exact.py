"""Reads a request in the only way that any server could read it.

Our proxy decides by what it reads. If the server behind it could read something else, that decision
is worth nothing. So whatever has two readings is refused.
"""

from __future__ import annotations

import json
from typing import Any


class Refused(Exception):
    """The request must not go out. The text says why."""


def _once(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise Refused("a name in it is there twice, so it can be read in two ways")
    return found


def _no_number(text: str) -> Any:
    raise Refused(f"{text} is not a number that every server knows")


def read(body: bytes) -> dict[str, Any]:
    try:
        # Not json.loads(body), which would also accept other encodings.
        asked = json.loads(body.decode(), object_pairs_hook=_once, parse_constant=_no_number)
    except (ValueError, RecursionError) as exc:
        raise Refused("it cannot be read") from exc
    if not isinstance(asked, dict):
        raise Refused("it cannot be read")
    # Some servers, Ollama among them, take "Model" for "model".
    if len({name.casefold() for name in asked}) != len(asked) or any(
        name != name.casefold() for name in asked
    ):
        raise Refused("a name in it is in capitals, so it can be read in two ways")
    return asked
