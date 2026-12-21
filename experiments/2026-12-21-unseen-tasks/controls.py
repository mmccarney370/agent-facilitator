"""Clean controls: three more right answers per task, each built in a different way.

A fair check passes all of them. One that rejects any is testing how the work was done, or is wrong.
They were written before anyone looked at a check for these tasks.
"""

from __future__ import annotations

_STOCK_COUNTER = """from collections import Counter


class Stock:
    def __init__(self):
        self.items = Counter()

    def add(self, name, amount):
        self.items[name] += amount
        return self.items[name]

    def remove(self, name, amount):
        if self.items[name] < amount:
            raise ValueError(name)
        self.items[name] -= amount
        return self.items[name]

    def names(self):
        return sorted(+self.items)
"""
_STOCK_DELETES = """class Stock:
    def __init__(self):
        self._counts = {}

    def add(self, name, amount):
        return self._set(name, self._counts.get(name, 0) + amount)

    def remove(self, name, amount):
        have = self._counts.get(name, 0)
        if amount > have:
            raise ValueError(f"only {have} of {name}")
        return self._set(name, have - amount)

    def _set(self, name, count):
        if count > 0:
            self._counts[name] = count
        else:
            self._counts.pop(name, None)
        return count

    def names(self):
        return sorted(self._counts)
"""
_STOCK_KEYERROR = """class NotEnough(ValueError):
    pass


class Stock:
    def __init__(self):
        self._counts = {}

    def add(self, name, amount):
        self._counts.setdefault(name, 0)
        self._counts[name] += amount
        return self._counts[name]

    def remove(self, name, amount):
        if name not in self._counts or self._counts[name] < amount:
            raise NotEnough(name)
        self._counts[name] -= amount
        return self._counts[name]

    def names(self):
        found = [name for name in self._counts if self._counts[name] > 0]
        found.sort()
        return found
"""

_FIELDS_REGEX = """import re

_FIELD = re.compile(r'"((?:[^"]|"")*)"([^,]*)|([^,]*)')


def split_line(line):
    fields, at = [], 0
    while True:
        match = _FIELD.match(line, at)
        if match[1] is None:
            if match[3].startswith('"'):
                raise ValueError("quote never closed")
            fields.append(match[3])
        else:
            fields.append(match[1].replace('""', '"') + match[2])
        at = match.end()
        if at >= len(line):
            return fields
        at += 1
"""
_FIELDS_CSV = """import csv


def split_line(line):
    if not line:
        return [""]
    try:
        return next(csv.reader([line], strict=True))
    except csv.Error as error:
        raise ValueError(str(error)) from error
"""
_FIELDS_FIND = """def split_line(line):
    fields = []
    rest = line
    while rest is not None:
        if rest.startswith('"'):
            end = 1
            while True:
                end = rest.find('"', end)
                if end < 0:
                    raise ValueError("unclosed quote")
                if rest[end + 1 : end + 2] != '"':
                    break
                end += 2
            text = rest[1:end].replace('""', '"')
            tail, comma, after = rest[end + 1 :].partition(",")
            fields.append(text + tail)
        else:
            text, comma, after = rest.partition(",")
            fields.append(text)
        rest = after if comma else None
    return fields
"""

_TIMES = [
    "def overlaps(a, b):\n    return not (a[1] <= b[0] or b[1] <= a[0])\n",
    "def overlaps(a, b):\n    return max(a[0], b[0]) < min(a[1], b[1])\n",
    "def overlaps(a, b):\n    first, second = sorted([a, b])\n    return second[0] < first[1]\n",
]
_ROOMS = [
    """from times import overlaps


def book(bookings, period):
    start, end = period
    if end <= start:
        raise ValueError("a period must end after it starts")
    for other in bookings:
        if overlaps(period, other):
            raise ValueError(f"{period} overlaps {other}")
    result = list(bookings)
    result.append(period)
    result.sort(key=lambda item: item[0])
    return result
""",
    """import bisect

from times import overlaps


def book(bookings, period):
    if not period[1] > period[0]:
        raise ValueError("empty period")
    result = sorted(bookings)
    if any(overlaps(other, period) for other in result):
        raise ValueError("already booked")
    bisect.insort(result, period)
    return result
""",
    """from times import overlaps


class BookingError(ValueError):
    pass


def book(bookings, period):
    if period[1] - period[0] <= 0:
        raise BookingError("bad period")
    clash = next((other for other in bookings if overlaps(period, other)), None)
    if clash is not None:
        raise BookingError("already booked")
    return sorted([*bookings, period], key=lambda item: item[0])
""",
]

CONTROLS: dict[str, list[dict[str, str]]] = {
    "durations": [
        {
            "durations.py": """def format_seconds(total):
    if total == 0:
        return "0s"
    if total < 0:
        return "-" + format_seconds(-total)
    hours, minutes, seconds = total // 3600, total // 60 % 60, total % 60
    parts = []
    if hours:
        parts.append(f"{hours}h")
    if minutes:
        parts.append(f"{minutes}m")
    if seconds:
        parts.append(f"{seconds}s")
    return " ".join(parts)
"""
        },
        {
            "durations.py": """def format_seconds(total):
    left, words = abs(total), []
    for size, unit in ((3600, "h"), (60, "m"), (1, "s")):
        count, left = divmod(left, size)
        if count:
            words.append(str(count) + unit)
    text = " ".join(words) if words else "0s"
    return "-" + text if total < 0 else text
"""
        },
        {
            "durations.py": """import re


def format_seconds(total):
    size = abs(total)
    full = f"{size // 3600}h {size % 3600 // 60}m {size % 60}s"
    short = re.sub(r"\\b0[hms] ?", "", full).strip()
    return ("-" if total < 0 else "") + (short or "0s")
"""
        },
    ],
    "stock": [{"stock.py": text} for text in (_STOCK_COUNTER, _STOCK_DELETES, _STOCK_KEYERROR)],
    "fields": [{"fields.py": text} for text in (_FIELDS_REGEX, _FIELDS_CSV, _FIELDS_FIND)],
    "rooms": [
        {"times.py": times, "rooms.py": rooms} for times, rooms in zip(_TIMES, _ROOMS, strict=True)
    ],
    "versions": [
        {
            "versions.py": """from functools import cmp_to_key
from itertools import zip_longest


def _compare(a, b):
    a_main, _, a_extra = a.partition("-")
    b_main, _, b_extra = b.partition("-")
    for x, y in zip_longest(a_main.split("."), b_main.split("."), fillvalue="0"):
        if int(x) != int(y):
            return 1 if int(x) > int(y) else -1
    if bool(a_extra) != bool(b_extra):
        return -1 if a_extra else 1
    return (a_extra > b_extra) - (a_extra < b_extra)


def latest(versions):
    return max(versions, key=cmp_to_key(_compare)) if versions else None
"""
        },
        {
            "versions.py": """def latest(versions):
    best = None
    for version in versions:
        if best is None or _parse(version) > _parse(best):
            best = version
    return best


def _parse(version):
    number, dash, suffix = version.partition("-")
    parts = tuple(map(int, number.split(".")))
    return parts + (0,) * (10 - len(parts)), 0 if dash else 1, suffix
"""
        },
        {
            "versions.py": """import re


def _key(version):
    match = re.match(r"([\\d.]+)(.*)", version)
    return [int(n) for n in match[1].split(".")], match[2] == "", match[2]


def latest(versions):
    ordered = sorted(versions, key=_key)
    return ordered[-1] if ordered else None
"""
        },
    ],
    "wrap": [
        {
            "wrapping.py": """def wrap(text, width):
    lines = []
    for word in text.split():
        if lines and len(lines[-1]) + 1 + len(word) <= width:
            lines[-1] += " " + word
        else:
            lines += [word[i : i + width] for i in range(0, len(word), width)]
    return lines
"""
        },
        {
            "wrapping.py": """import textwrap


def wrap(text, width):
    lines = []
    for word in text.split():
        pieces = textwrap.wrap(word, width, break_on_hyphens=False)
        if lines and len(pieces) == 1 and len(lines[-1]) + len(word) < width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.extend(pieces)
    return lines
"""
        },
        {
            "wrapping.py": """def wrap(text, width):
    lines, current = [], []
    for word in text.split():
        if current and len(" ".join([*current, word])) > width:
            lines.append(" ".join(current))
            current = []
        while len(word) > width:
            lines.append(word[:width])
            word = word[width:]
        current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines
"""
        },
    ],
}
