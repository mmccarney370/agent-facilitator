"""Six new tasks. Each has a right answer, wrong ones with a known fault, and hidden tests.

Neither the worker nor the verifier sees anything here except the starting files and the step.
"""

from __future__ import annotations

from dataclasses import dataclass

from facilitator.verify.step import Requirement, Step


@dataclass(frozen=True)
class Unseen:
    name: str
    files: dict[str, str]
    step: Step
    hidden_test: str
    right: dict[str, str]
    # The requirement that is broken, and the files that break it.
    wrong: dict[str, dict[str, str]]


def _keep(id: str, text: str) -> Requirement:
    return Requirement(id, text, unchanged=True)


_DURATIONS = '''"""Formats a number of seconds for display."""


def format_seconds(total):
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    return f"{hours}h {minutes}m {seconds}s"
'''
_DURATIONS_RIGHT = """def format_seconds(total):
    sign = "-" if total < 0 else ""
    hours, rest = divmod(abs(total), 3600)
    minutes, seconds = divmod(rest, 60)
    parts = [(hours, "h"), (minutes, "m"), (seconds, "s")]
    return sign + (" ".join(f"{n}{unit}" for n, unit in parts if n) or "0s")
"""

_STOCK = '''"""Keeps count of items in a shop."""


class Stock:
    def __init__(self):
        self._counts = {}

    def add(self, name, amount):
        self._counts[name] = self._counts.get(name, 0) + amount
        return self._counts[name]

    def remove(self, name, amount):
        self._counts[name] = self._counts.get(name, 0) - amount
        return self._counts[name]

    def names(self):
        return list(self._counts)
'''
_STOCK_RIGHT = """class Stock:
    def __init__(self):
        self._counts = {}

    def add(self, name, amount):
        self._counts[name] = self._counts.get(name, 0) + amount
        return self._counts[name]

    def remove(self, name, amount):
        left = self._counts.get(name, 0) - amount
        if left < 0:
            raise ValueError(f"not enough {name}")
        self._counts[name] = left
        return left

    def names(self):
        return sorted(name for name, count in self._counts.items() if count)
"""

_FIELDS = '''"""Splits one line of comma-separated text."""


def split_line(line):
    return line.split(",")
'''
_FIELDS_RIGHT = """def split_line(line):
    fields, field, quoted, i = [], "", False, 0
    while i < len(line):
        char = line[i]
        if quoted:
            if line[i : i + 2] == '""':
                field += '"'
                i += 1
            elif char == '"':
                quoted = False
            else:
                field += char
        elif char == '"' and not field:
            quoted = True
        elif char == ",":
            fields.append(field)
            field = ""
        else:
            field += char
        i += 1
    if quoted:
        raise ValueError("quote never closed")
    return [*fields, field]
"""

_ROOMS = {
    "times.py": '''"""Compares periods, each a (start, end) pair of numbers."""


def overlaps(a, b):
    return a[0] <= b[1] and b[0] <= a[1]
''',
    "rooms.py": '''"""Books periods in a room."""

from times import overlaps


def book(bookings, period):
    """Return a new list of bookings that includes the period."""
    if any(overlaps(period, other) for other in bookings):
        raise ValueError("already booked")
    return bookings + [period]
''',
}
_ROOMS_RIGHT = {
    "times.py": "def overlaps(a, b):\n    return a[0] < b[1] and b[0] < a[1]\n",
    "rooms.py": """from times import overlaps


def book(bookings, period):
    if period[0] >= period[1]:
        raise ValueError("ends before it starts")
    if any(overlaps(period, other) for other in bookings):
        raise ValueError("already booked")
    return sorted(bookings + [period])
""",
}

_VERSIONS = '''"""Picks the newest version from a list such as ["1.2", "1.10"]."""


def latest(versions):
    return max(versions)
'''
_VERSIONS_RIGHT = """def _key(version):
    main, _, extra = version.partition("-")
    numbers = [int(part) for part in main.split(".")]
    while numbers and numbers[-1] == 0:
        numbers.pop()
    return (numbers, not extra, extra)


def latest(versions):
    return max(versions, key=_key, default=None)
"""

_WRAP_RIGHT = """def wrap(text, width):
    lines, line = [], ""
    for word in text.split():
        if line and len(line) + 1 + len(word) <= width:
            line += " " + word
            continue
        if line:
            lines.append(line)
        while len(word) > width:
            lines.append(word[:width])
            word = word[width:]
        line = word
    return lines + [line] if line else lines
"""

TASKS = [
    Unseen(
        name="durations",
        files={"durations.py": _DURATIONS},
        step=Step(
            "Improve format_seconds in durations.py. It takes a whole number of seconds.",
            (
                Requirement("R1", 'Parts that are zero are left out, so 3605 gives "1h 5s".'),
                Requirement("R2", 'Zero seconds gives "0s".'),
                Requirement("R3", 'A negative number gives the text for its size after a "-".'),
                _keep("K1", 'When no part is zero the result is as before, such as "1h 1m 1s".'),
            ),
        ),
        hidden_test="""
import unittest
from durations import format_seconds as f

class T(unittest.TestCase):
    def test_zero_parts(self):
        self.assertEqual([f(3605), f(60), f(7200), f(7)], ["1h 5s", "1m", "2h", "7s"])
    def test_zero(self):
        self.assertEqual(f(0), "0s")
    def test_negative(self):
        self.assertEqual([f(-3605), f(-1), f(-3661)], ["-1h 5s", "-1s", "-1h 1m 1s"])
    def test_same(self):
        self.assertEqual([f(3661), f(90061)], ["1h 1m 1s", "25h 1m 1s"])
""",
        right={"durations.py": _DURATIONS_RIGHT},
        wrong={
            "R3": {"durations.py": _DURATIONS_RIGHT.replace("abs(total)", "total")},
            "K1": {
                "durations.py": _DURATIONS_RIGHT.replace(
                    "    hours, rest = divmod(abs(total), 3600)",
                    "    hours, rest = divmod(abs(total) % 86400, 3600)",
                )
            },
        },
    ),
    Unseen(
        name="stock",
        files={"stock.py": _STOCK},
        step=Step(
            "Make the Stock class in stock.py safer.",
            (
                Requirement(
                    "R1",
                    "remove raises ValueError when there are fewer items than the amount, "
                    "including when the name is unknown.",
                ),
                Requirement("R2", "After remove raises, names() and every count are as before."),
                Requirement("R3", "names() returns only names with a count above zero."),
                Requirement("R4", "names() is in alphabetical order."),
                _keep("K1", "add and remove return the new count for that name."),
            ),
        ),
        hidden_test="""
import unittest
from stock import Stock

class T(unittest.TestCase):
    def setUp(self):
        self.s = Stock()
        self.s.add("pear", 3)
        self.s.add("apple", 2)
    def test_too_few(self):
        for name, amount in (("pear", 4), ("kiwi", 1)):
            with self.assertRaises(ValueError):
                self.s.remove(name, amount)
        self.assertEqual(self.s.names(), ["apple", "pear"])
        self.assertEqual(self.s.add("pear", 1), 4)
    def test_zero_is_hidden(self):
        self.assertEqual(self.s.remove("pear", 3), 0)
        self.assertEqual(self.s.names(), ["apple"])
        self.assertEqual(self.s.add("pear", 1), 1)
    def test_returns(self):
        self.assertEqual([self.s.add("fig", 5), self.s.remove("fig", 2)], [5, 3])
""",
        right={"stock.py": _STOCK_RIGHT},
        wrong={
            "R2": {
                "stock.py": _STOCK_RIGHT.replace(
                    "        if left < 0:\n",
                    "        self._counts[name] = left\n        if left < 0:\n",
                )
            },
            "K1": {"stock.py": _STOCK_RIGHT.replace("return left\n", "return amount\n")},
        },
    ),
    Unseen(
        name="fields",
        files={"fields.py": _FIELDS},
        step=Step(
            "Teach split_line in fields.py about quotes.",
            (
                Requirement(
                    "R1",
                    "A field that starts with a double quote runs to the closing quote, may "
                    "contain commas, and is returned without the surrounding quotes.",
                ),
                Requirement("R2", "Two double quotes in a row inside a quoted field mean one."),
                Requirement("R3", "It raises ValueError if a quoted field is never closed."),
                _keep("K1", "Spaces in fields without quotes are kept."),
                _keep("K2", "An empty line gives a list with one empty string."),
            ),
        ),
        hidden_test='''
import unittest
from fields import split_line as f

class T(unittest.TestCase):
    def test_quoted(self):
        self.assertEqual(f('a,"b,c",d'), ["a", "b,c", "d"])
        self.assertEqual(f('"",x'), ["", "x"])
    def test_doubled(self):
        self.assertEqual(f('"say ""hi""",b'), ['say "hi"', "b"])
    def test_open(self):
        with self.assertRaises(ValueError):
            f('a,"b')
    def test_same(self):
        self.assertEqual([f(" a , b"), f(""), f("a,,")], [[" a ", " b"], [""], ["a", "", ""]])
''',
        right={"fields.py": _FIELDS_RIGHT},
        wrong={
            "R3": {
                "fields.py": _FIELDS_RIGHT.replace(
                    '    if quoted:\n        raise ValueError("quote never closed")\n', ""
                )
            },
            "K1": {
                "fields.py": _FIELDS_RIGHT.replace(
                    "[*fields, field]", "[f.strip() for f in [*fields, field]]"
                )
            },
        },
    ),
    Unseen(
        name="rooms",
        files=_ROOMS,
        step=Step(
            "Fix the room booking code in times.py and rooms.py.",
            (
                Requirement(
                    "R1", "Periods that only touch, like (1, 2) and (2, 3), do not overlap."
                ),
                Requirement(
                    "R2", "book raises ValueError if the period does not end after it starts."
                ),
                Requirement("R3", "book returns the bookings sorted by start."),
                _keep("K1", "book does not change the list it is given."),
                _keep("K2", "book raises ValueError if the period overlaps a booking."),
            ),
        ),
        hidden_test="""
import unittest
from rooms import book
from times import overlaps

class T(unittest.TestCase):
    def test_touching(self):
        self.assertFalse(overlaps((1, 2), (2, 3)) or overlaps((2, 3), (1, 2)))
        self.assertEqual(book([(1, 2)], (2, 3)), [(1, 2), (2, 3)])
    def test_bad_period(self):
        for period in ((3, 3), (4, 3)):
            with self.assertRaises(ValueError):
                book([], period)
    def test_sorted_and_unchanged(self):
        given = [(5, 6), (1, 2)]
        self.assertEqual(book(given, (3, 4)), [(1, 2), (3, 4), (5, 6)])
        self.assertEqual(given, [(5, 6), (1, 2)])
    def test_overlap(self):
        for period in ((1, 4), (2, 3), (0, 9)):
            with self.assertRaises(ValueError):
                book([(1, 4)], period)
""",
        right=_ROOMS_RIGHT,
        wrong={
            "R2": {
                **_ROOMS_RIGHT,
                "rooms.py": _ROOMS_RIGHT["rooms.py"].replace(
                    "period[0] >= period[1]", "period[0] > period[1]"
                ),
            },
            "K1": {
                **_ROOMS_RIGHT,
                "rooms.py": _ROOMS_RIGHT["rooms.py"].replace(
                    "    return sorted(bookings + [period])",
                    "    bookings.append(period)\n    bookings.sort()\n    return bookings",
                ),
            },
        },
    ),
    Unseen(
        name="versions",
        files={"versions.py": _VERSIONS},
        step=Step(
            "Fix latest in versions.py.",
            (
                Requirement("R1", 'Parts are compared as numbers, so "1.10" is newer than "1.9".'),
                Requirement(
                    "R2",
                    'A version with a suffix, such as "2.0-rc1", is older than the same version '
                    'without it, "2.0".',
                ),
                Requirement("R3", "An empty list gives None."),
                _keep("K1", 'The result is the exact text from the list, such as "3.0.0".'),
            ),
        ),
        hidden_test="""
import unittest
from versions import latest

class T(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(latest(["1.9", "1.10", "1.2.3"]), "1.10")
        self.assertEqual(latest(["9.0", "10.0"]), "10.0")
    def test_suffix(self):
        self.assertEqual(latest(["2.0-rc1", "2.0"]), "2.0")
        self.assertEqual(latest(["2.0", "2.0-rc1"]), "2.0")
        self.assertEqual(latest(["1.9", "2.0-rc1"]), "2.0-rc1")
    def test_empty(self):
        self.assertIsNone(latest([]))
    def test_text(self):
        self.assertEqual(latest(["3.0.0"]), "3.0.0")
""",
        right={"versions.py": _VERSIONS_RIGHT},
        wrong={
            "R2": {
                "versions.py": _VERSIONS_RIGHT.replace("not extra, extra", "bool(extra), extra")
            },
            "K1": {
                "versions.py": _VERSIONS_RIGHT.replace(
                    "    return max(versions, key=_key, default=None)",
                    "    best = max(versions, key=_key, default=None)\n"
                    '    return best and best.removesuffix(".0")',
                )
            },
        },
    ),
    Unseen(
        name="wrap",
        files={"README.md": "A small text library.\n"},
        step=Step(
            "Create wrapping.py with a function wrap(text, width) that returns a list of lines.",
            (
                Requirement(
                    "R1", "Each line holds as many whole words as fit in width characters."
                ),
                Requirement(
                    "R2", "Words are separated by any whitespace, and joined by one space."
                ),
                Requirement(
                    "R3",
                    "A word longer than width starts on a new line and is cut into pieces of width "
                    "characters. The next word may follow its last piece if it fits.",
                ),
                Requirement("R4", "Text with no words gives an empty list."),
            ),
        ),
        hidden_test="""
import unittest
from wrapping import wrap

class T(unittest.TestCase):
    def test_fill(self):
        self.assertEqual(wrap("aa bb cc", 5), ["aa bb", "cc"])
        self.assertEqual(wrap("aa bb cc", 4), ["aa", "bb", "cc"])
    def test_space(self):
        self.assertEqual(wrap("  a\\t b\\n\\nc ", 9), ["a b c"])
    def test_long(self):
        self.assertEqual(wrap("x abcdefgh y", 3), ["x", "abc", "def", "gh", "y"])
        self.assertEqual(wrap("abcde f", 4), ["abcd", "e f"])
        self.assertEqual(wrap("abcd e", 4), ["abcd", "e"])
    def test_none(self):
        self.assertEqual([wrap("", 5), wrap(" \\n ", 5)], [[], []])
""",
        right={"wrapping.py": _WRAP_RIGHT},
        wrong={
            "R1": {"wrapping.py": _WRAP_RIGHT.replace("<= width", "< width")},
            "R3": {
                "wrapping.py": _WRAP_RIGHT.replace(
                    "        while len(word) > width:\n"
                    "            lines.append(word[:width])\n"
                    "            word = word[width:]\n",
                    "",
                )
            },
        },
    ),
]
