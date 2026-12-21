"""Random changes to any JSON value.

This file knows nothing about the record or its checker, and must not import either.
"""

from __future__ import annotations

import copy
import json
import random
from collections.abc import Iterator
from typing import Any

Spot = tuple[Any, Any]  # A list or object, and the index or key in it.


def spots(value: Any) -> Iterator[Spot]:
    keys = value if isinstance(value, dict) else range(len(value))
    for key in keys:
        yield value, key
        if isinstance(value[key], (dict, list)):
            yield from spots(value[key])


def other(value: Any, rng: random.Random) -> Any:
    """Another value of the same kind."""
    if isinstance(value, bool):
        return not value
    if isinstance(value, int):
        return value + rng.choice([-10, -2, -1, 1, 2, 10])
    if isinstance(value, str) and value:
        at = rng.randrange(len(value))
        return rng.choice(
            [value[:at] + rng.choice("0123456789abcdef") + value[at + 1 :], value[:at], ""]
        )
    return rng.choice([None, 0, "x"])


def _same(a: Any, b: Any) -> bool:
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def mutate(value: Any, rng: random.Random) -> tuple[Any, str]:
    """A copy with one random change, and what the change was. It always differs."""
    while True:
        new = copy.deepcopy(value)
        every = list(spots(new))
        holder, key = rng.choice(every)
        how = rng.choice(["change", "remove", "repeat", "swap"])
        if how == "change":
            holder[key] = other(holder[key], rng)
        elif how == "remove":
            del holder[key]
        elif how == "repeat" and isinstance(holder, list):
            holder.insert(rng.randrange(len(holder) + 1), copy.deepcopy(holder[key]))
        elif how == "repeat":
            holder[f"{key}_2"] = copy.deepcopy(holder[key])
        else:
            # With a value of the same kind, which is harder to notice.
            alike = [spot for spot in every if type(spot[0][spot[1]]) is type(holder[key])]
            there, place = rng.choice(alike)
            a, b = copy.deepcopy(holder[key]), copy.deepcopy(there[place])
            holder[key] = b
            there[place] = a
        if not _same(new, value):
            return new, f"{how} {key}"
