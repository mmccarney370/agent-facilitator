"""Six more tasks, none seen before. Each has right answers, wrong ones and hidden tests.

The first right answer and the three after it are clean controls: all are correct, and each is built
in a different way. Neither the worker nor the verifier sees anything here except the starting files
and the step. All of it was written before either model wrote a check for these tasks.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "2026-12-21-unseen-tasks"))
from unseen import Unseen

from facilitator.verify.step import Requirement, Step


def _keep(id: str, text: str) -> Requirement:
    return Requirement(id, text, unchanged=True)


_SLUGS = '''"""Turns titles into names for web addresses."""


def slugify(title):
    return title.lower().replace(" ", "-")
'''
_SLUGS_RIGHT = """import re


def slugify(title):
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "untitled"
"""
_SLUGS_FINDALL = """import re


def slugify(title):
    words = re.findall("[a-z0-9]+", title.lower())
    return "-".join(words) if words else "untitled"
"""
_SLUGS_SPLIT = """from string import ascii_lowercase, digits


def slugify(title):
    kept = (c if c in ascii_lowercase + digits else " " for c in title.lower())
    return "-".join("".join(kept).split()) or "untitled"
"""
_SLUGS_LOOP = """def slugify(title):
    slug = ""
    gap = False
    for char in title.lower():
        if "a" <= char <= "z" or "0" <= char <= "9":
            if gap and slug:
                slug += "-"
            slug += char
            gap = False
        else:
            gap = True
    if not slug:
        return "untitled"
    return slug
"""

_BANK = '''"""Moves money between accounts, which are a dict from name to balance."""


def transfer(accounts, source, target, amount):
    accounts[source] -= amount
    accounts[target] += amount
'''
_BANK_RIGHT = """def transfer(accounts, source, target, amount):
    if amount <= 0:
        raise ValueError("amount must be positive")
    have = accounts[source]
    accounts[target]
    if have < amount:
        raise ValueError("not enough money")
    accounts[source] -= amount
    accounts[target] += amount
"""
_BANK_COPY = """def transfer(accounts, source, target, amount):
    for name in (source, target):
        if name not in accounts:
            raise KeyError(name)
    after = dict(accounts)
    after[source] -= amount
    if amount <= 0 or after[source] < 0:
        raise ValueError(amount)
    after[target] += amount
    accounts.update(after)
"""
_BANK_UNDO = """class TransferError(ValueError):
    pass


def transfer(accounts, source, target, amount):
    saved = dict(accounts)
    try:
        accounts[source] -= amount
        if accounts[source] < 0 or not amount > 0:
            raise TransferError("refused")
        accounts[target] += amount
    except Exception:
        accounts.clear()
        accounts.update(saved)
        raise
"""
_BANK_HELPER = """def _check(accounts, source, target, amount):
    if amount <= 0:
        raise ValueError(f"cannot move {amount}")
    if target not in accounts:
        raise KeyError(target)
    if accounts[source] - amount < 0:
        raise ValueError(f"{source} has too little")


def transfer(accounts, source, target, amount):
    _check(accounts, source, target, amount)
    for name, change in ((source, -amount), (target, amount)):
        accounts[name] = accounts[name] + change
"""

_RECENT = '''"""Remembers a limited number of values."""


class Recent:
    def __init__(self, size):
        self.size = size
        self._items = {}

    def set(self, key, value):
        if len(self._items) >= self.size:
            self._items.pop(next(iter(self._items)))
        self._items[key] = value

    def get(self, key):
        return self._items.get(key)

    def __len__(self):
        return len(self._items)
'''
_RECENT_RIGHT = """class Recent:
    def __init__(self, size):
        self.size = size
        self._items = {}

    def set(self, key, value):
        self._items.pop(key, None)
        if len(self._items) >= self.size:
            self._items.pop(next(iter(self._items)))
        self._items[key] = value

    def get(self, key):
        if key not in self._items:
            return None
        self._items[key] = self._items.pop(key)
        return self._items[key]

    def __len__(self):
        return len(self._items)
"""
_RECENT_ORDERED = """from collections import OrderedDict


class Recent:
    def __init__(self, size):
        self.size = size
        self.data = OrderedDict()

    def set(self, key, value):
        self.data[key] = value
        self.data.move_to_end(key)
        while len(self.data) > self.size:
            self.data.popitem(last=False)

    def get(self, key):
        if key in self.data:
            self.data.move_to_end(key)
        return self.data.get(key)

    def __len__(self):
        return len(self.data)
"""
_RECENT_CLOCK = """import itertools


class Recent:
    def __init__(self, size):
        self.size = size
        self._values = {}
        self._used = {}
        self._clock = itertools.count()

    def set(self, key, value):
        if key not in self._values and len(self._values) >= self.size:
            oldest = min(self._used, key=self._used.get)
            del self._values[oldest], self._used[oldest]
        self._values[key] = value
        self._used[key] = next(self._clock)

    def get(self, key):
        if key in self._values:
            self._used[key] = next(self._clock)
            return self._values[key]

    def __len__(self):
        return len(self._values)
"""
_RECENT_LIST = """class Recent:
    def __init__(self, size):
        self.size = size
        self._pairs = []

    def _take(self, key):
        for i, (name, value) in enumerate(self._pairs):
            if name == key:
                del self._pairs[i]
                return [value]
        return []

    def set(self, key, value):
        self._take(key)
        self._pairs.append((key, value))
        self._pairs = self._pairs[-self.size :]

    def get(self, key):
        found = self._take(key)
        for value in found:
            self._pairs.append((key, value))
            return value
        return None

    def __len__(self):
        return len(self._pairs)
"""

_TABLE_RIGHT = """def render(rows):
    widths = [max(map(len, column)) for column in zip(*rows)]
    lines = []
    for row in rows:
        cells = [cell.ljust(width) for cell, width in zip(row, widths)]
        lines.append(" | ".join(cells).rstrip(" "))
    return "\\n".join(lines)
"""
_TABLE_FORMAT = """def render(rows):
    if not rows:
        return ""
    count = len(rows[0])
    widths = [max(len(row[i]) for row in rows) for i in range(count)]
    pattern = " | ".join(f"{{:<{width}}}" for width in widths)
    return "\\n".join(pattern.format(*row).rstrip() for row in rows)
"""
_TABLE_LOOP = """def render(rows):
    widths = {}
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths.get(i, 0), len(cell))
    text = ""
    for number, row in enumerate(rows):
        line = ""
        for i, cell in enumerate(row):
            if i:
                line += " | "
            line += cell + " " * (widths[i] - len(cell))
        while line.endswith(" "):
            line = line[:-1]
        text += ("\\n" if number else "") + line
    return text
"""
_TABLE_COLUMNS = """def _pad(column):
    width = len(max(column, key=len))
    return [cell + " " * (width - len(cell)) for cell in column]


def render(rows):
    padded = [_pad(column) for column in zip(*rows)]
    return "\\n".join(" | ".join(row).rstrip() for row in zip(*padded))
"""

_OPTIONS = '''"""Splits command-line words into options and the rest."""


def parse(words):
    options, rest = {}, []
    for word in words:
        if word.startswith("--"):
            name, value = word[2:].split("=")
            options[name] = value
        else:
            rest.append(word)
    return options, rest
'''
_OPTIONS_RIGHT = """def parse(words):
    options, rest = {}, []
    for i, word in enumerate(words):
        if word == "--":
            rest += words[i + 1 :]
            break
        if word.startswith("--"):
            name, equals, value = word[2:].partition("=")
            options[name] = value if equals else True
        else:
            rest.append(word)
    return options, rest
"""
_OPTIONS_ITER = """def parse(words):
    options = {}
    rest = []
    words = iter(words)
    for word in words:
        if word == "--":
            rest.extend(words)
        elif not word.startswith("--"):
            rest.append(word)
        elif "=" in word:
            name, value = word[2:].split("=", 1)
            options[name] = value
        else:
            options[word[2:]] = True
    return options, rest
"""
_OPTIONS_CUT = """def parse(words):
    words = list(words)
    cut = words.index("--") if "--" in words else len(words)
    first, last = words[:cut], words[cut + 1 :]
    options = {}
    for word in first:
        if word.startswith("--"):
            pair = word[2:].split("=", maxsplit=1)
            options[pair[0]] = pair[1] if len(pair) == 2 else True
    return options, [word for word in first if not word.startswith("--")] + last
"""
_OPTIONS_REGEX = """import re


def parse(words):
    options, rest, done = {}, [], False
    for word in words:
        match = re.fullmatch(r"--([^=]+)(?:=(.*))?", word, re.DOTALL)
        if done:
            rest.append(word)
        elif word == "--":
            done = True
        elif match:
            options[match[1]] = True if match[2] is None else match[2]
        else:
            rest.append(word)
    return (options, rest)
"""

_MONTHS = '''"""Moves dates by whole months."""

from datetime import date


def add_months(day, months):
    return date(day.year, day.month + months, day.day)
'''
_MONTHS_RIGHT = """from calendar import monthrange
from datetime import date


def add_months(day, months):
    years, month = divmod(day.month - 1 + months, 12)
    year, month = day.year + years, month + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))
"""
_MONTHS_TRY = """def add_months(day, months):
    total = day.year * 12 + day.month - 1 + months
    number = day.day
    while True:
        try:
            return day.replace(year=total // 12, month=total % 12 + 1, day=number)
        except ValueError:
            number -= 1
"""
_MONTHS_STEP = """from datetime import date, timedelta


def add_months(day, months):
    year, month = day.year, day.month
    for _ in range(abs(months)):
        month += 1 if months > 0 else -1
        if month == 13:
            year, month = year + 1, 1
        elif month == 0:
            year, month = year - 1, 12
    after = date(year + month // 12, month % 12 + 1, 1)
    last = (after - timedelta(days=1)).day
    return date(year, month, min(last, day.day))
"""
_MONTHS_TABLE = """from datetime import date

DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def add_months(day, months):
    index = day.month - 1 + months
    year = day.year + index // 12
    index %= 12
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    last = 29 if index == 1 and leap else DAYS[index]
    return date(year, index + 1, day.day if day.day < last else last)
"""

TASKS = [
    Unseen(
        name="slugs",
        files={"slugs.py": _SLUGS},
        step=Step(
            "Fix slugify in slugs.py.",
            (
                Requirement(
                    "R1",
                    "Any run of characters other than the letters a-z and the digits 0-9 becomes "
                    'one hyphen, so "a -- b" gives "a-b".',
                ),
                Requirement("R2", "The result never starts or ends with a hyphen."),
                Requirement("R3", 'If nothing is left, the result is "untitled".'),
                _keep("K1", 'Capital letters become small, so "Hello" gives "hello".'),
            ),
        ),
        hidden_test="""
import unittest
from slugs import slugify

class T(unittest.TestCase):
    def test_runs(self):
        self.assertEqual(slugify("a -- b"), "a-b")
        self.assertEqual(slugify("one_two.three"), "one-two-three")
        self.assertEqual(slugify("caf\\u00e9 bar"), "caf-bar")
    def test_ends(self):
        self.assertEqual(slugify("  hi there! "), "hi-there")
    def test_nothing(self):
        self.assertEqual([slugify(""), slugify("?!")], ["untitled"] * 2)
    def test_small(self):
        self.assertEqual(slugify("Hello"), "hello")
""",
        right={"slugs.py": _SLUGS_RIGHT},
        wrong={
            "R2": {"slugs.py": _SLUGS_RIGHT.replace('.strip("-")', '.rstrip("-")')},
            "R3": {"slugs.py": _SLUGS_RIGHT.replace(' or "untitled"', "")},
        },
    ),
    Unseen(
        name="bank",
        files={"bank.py": _BANK},
        step=Step(
            "Fix transfer in bank.py.",
            (
                Requirement("R1", "It raises ValueError if the amount is zero or less."),
                Requirement("R2", "It raises ValueError if the source has less than the amount."),
                Requirement("R3", "When it raises any error, no balance has changed."),
                _keep("K1", "It raises KeyError if the source or the target does not exist."),
                _keep("K2", "Moving the whole balance is allowed and leaves the source at 0."),
            ),
        ),
        hidden_test="""
import unittest
from bank import transfer

class T(unittest.TestCase):
    def refuses(self, error, *args):
        accounts = {"a": 5, "b": 1}
        with self.assertRaises(error):
            transfer(accounts, *args)
        self.assertEqual(accounts, {"a": 5, "b": 1})
    def test_amount(self):
        self.refuses(ValueError, "a", "b", 0)
        self.refuses(ValueError, "a", "b", -1)
    def test_too_little(self):
        self.refuses(ValueError, "a", "b", 6)
    def test_unknown(self):
        self.refuses(KeyError, "a", "x", 1)
        self.refuses(KeyError, "x", "a", 1)
    def test_all(self):
        accounts = {"a": 5, "b": 1}
        transfer(accounts, "a", "b", 5)
        self.assertEqual(accounts, {"a": 0, "b": 6})
""",
        right={"bank.py": _BANK_RIGHT},
        wrong={
            "R3": {"bank.py": _BANK_RIGHT.replace("    accounts[target]\n", "", 1)},
            "K2": {"bank.py": _BANK_RIGHT.replace("have < amount", "have <= amount")},
        },
    ),
    Unseen(
        name="recent",
        files={"recent.py": _RECENT},
        step=Step(
            "Fix the Recent class in recent.py.",
            (
                Requirement("R1", "Setting a key that is already there drops no other key."),
                Requirement(
                    "R2",
                    "When a new key does not fit, the key that was set or read longest ago is "
                    "dropped.",
                ),
                _keep("K1", "get returns None for a key that is not there."),
                _keep("K2", "It never holds more keys than its size."),
            ),
        ),
        hidden_test="""
import unittest
from recent import Recent

class T(unittest.TestCase):
    def filled(self):
        recent = Recent(2)
        recent.set("a", 1)
        recent.set("b", 2)
        return recent
    def test_set_again(self):
        recent = self.filled()
        recent.set("b", 3)
        self.assertEqual((recent.get("a"), recent.get("b"), len(recent)), (1, 3, 2))
    def test_read_counts(self):
        recent = self.filled()
        recent.get("a")
        recent.set("c", 3)
        self.assertEqual([recent.get(k) for k in "abc"], [1, None, 3])
    def test_set_counts(self):
        recent = self.filled()
        recent.set("a", 9)
        recent.set("c", 3)
        self.assertEqual([recent.get(k) for k in "abc"], [9, None, 3])
    def test_missing_and_size(self):
        recent = self.filled()
        self.assertIsNone(recent.get("x"))
        for key in "cdef":
            recent.set(key, 0)
            self.assertEqual(len(recent), 2)
""",
        right={"recent.py": _RECENT_RIGHT},
        wrong={
            "R2": {
                "recent.py": _RECENT_RIGHT.replace(
                    "        self._items[key] = self._items.pop(key)\n", ""
                )
            },
            "K2": {
                "recent.py": _RECENT_RIGHT.replace(
                    "len(self._items) >= self.size", "len(self._items) > self.size"
                )
            },
        },
    ),
    Unseen(
        name="table",
        files={"README.md": "A small library for text reports.\n"},
        step=Step(
            "Create table.py with a function render(rows). Each row is a list of strings, all rows "
            "have the same length, and the result is one string.",
            (
                Requirement("R1", 'There is one line per row, joined by "\\n".'),
                Requirement(
                    "R2",
                    'Cells are separated by " | ", and shorter cells are padded with spaces on the '
                    "right to the width of the longest cell in their column.",
                ),
                Requirement("R3", "No line ends with a space."),
                Requirement("R4", "An empty list of rows gives an empty string."),
            ),
        ),
        hidden_test="""
import unittest
from table import render

class T(unittest.TestCase):
    def test_padded(self):
        rows = [["a", "bb", "c"], ["ddd", "e", "f"]]
        self.assertEqual(render(rows), "a   | bb | c\\nddd | e  | f")
    def test_line_ends(self):
        self.assertEqual(render([["a", "b"], ["c", "ddd"]]), "a | b\\nc | ddd")
    def test_empty_and_single(self):
        self.assertEqual(render([]), "")
        self.assertEqual(render([["x"]]), "x")
""",
        right={"table.py": _TABLE_RIGHT},
        wrong={
            "R2": {"table.py": _TABLE_RIGHT.replace("cell.ljust", "cell.rjust")},
            "R3": {"table.py": _TABLE_RIGHT.replace('.rstrip(" ")', "")},
        },
    ),
    Unseen(
        name="options",
        files={"options.py": _OPTIONS},
        step=Step(
            "Fix parse in options.py.",
            (
                Requirement("R1", 'A word like "--verbose", with no "=", gives the value True.'),
                Requirement(
                    "R2",
                    'Only the first "=" splits, so "--where=a=b" gives {"where": "a=b"}.',
                ),
                Requirement(
                    "R3",
                    'The word "--" is dropped, and every word after it goes to the rest, even one '
                    'that starts with "--".',
                ),
                _keep("K1", "Words that do not start with -- go to the rest, in order."),
            ),
        ),
        hidden_test="""
import unittest
from options import parse

class T(unittest.TestCase):
    def test_flag(self):
        self.assertEqual(parse(["--verbose"]), ({"verbose": True}, []))
        self.assertEqual(parse(["--name="]), ({"name": ""}, []))
    def test_first_equals(self):
        self.assertEqual(parse(["--where=a=b"]), ({"where": "a=b"}, []))
    def test_stop(self):
        self.assertEqual(parse(["x", "--", "--y=1", "--", "z"]), ({}, ["x", "--y=1", "--", "z"]))
    def test_rest(self):
        self.assertEqual(parse(["b", "--n=1", "a", "-c"]), ({"n": "1"}, ["b", "a", "-c"]))
""",
        right={"options.py": _OPTIONS_RIGHT},
        wrong={
            "R2": {"options.py": _OPTIONS_RIGHT.replace(".partition", ".rpartition")},
            "R3": {
                "options.py": _OPTIONS_RIGHT.replace(
                    "            rest += words[i + 1 :]\n            break\n",
                    "            continue\n",
                )
            },
        },
    ),
    Unseen(
        name="months",
        files={"months.py": _MONTHS},
        step=Step(
            "Fix add_months in months.py. It takes a datetime.date and a number of months.",
            (
                Requirement(
                    "R1", "It can cross into other years, so November 2023 plus 3 is February 2024."
                ),
                Requirement("R2", "The number of months can be negative, also across years."),
                Requirement(
                    "R3",
                    "If the new month is too short for the day, the result is the last day of that "
                    "month.",
                ),
                _keep("K1", "Otherwise the day of the month stays the same."),
            ),
        ),
        hidden_test="""
import unittest
from datetime import date
from months import add_months

class T(unittest.TestCase):
    def test_years(self):
        self.assertEqual(add_months(date(2023, 11, 5), 3), date(2024, 2, 5))
        self.assertEqual(add_months(date(2023, 11, 5), 1), date(2023, 12, 5))
        self.assertEqual(add_months(date(2023, 1, 5), 24), date(2025, 1, 5))
    def test_negative(self):
        self.assertEqual(add_months(date(2024, 1, 9), -1), date(2023, 12, 9))
        self.assertEqual(add_months(date(2024, 3, 9), -15), date(2022, 12, 9))
    def test_short_month(self):
        self.assertEqual(add_months(date(2024, 1, 31), 1), date(2024, 2, 29))
        self.assertEqual(add_months(date(2023, 1, 31), 1), date(2023, 2, 28))
        self.assertEqual(add_months(date(2023, 5, 31), -1), date(2023, 4, 30))
    def test_same_day(self):
        self.assertEqual(add_months(date(2024, 1, 15), 2), date(2024, 3, 15))
""",
        right={"months.py": _MONTHS_RIGHT},
        wrong={
            "R1": {
                "months.py": _MONTHS_RIGHT.replace(
                    "divmod(day.month - 1 + months, 12)", "divmod(day.month + months, 12)"
                ).replace("month + 1\n", "month or 12\n")
            },
            "R3": {
                "months.py": _MONTHS_RIGHT.replace(
                    "min(day.day, monthrange(year, month)[1])", "min(day.day, 28)"
                )
            },
        },
    ),
]

CONTROLS: dict[str, list[dict[str, str]]] = {
    "slugs": [{"slugs.py": code} for code in (_SLUGS_FINDALL, _SLUGS_SPLIT, _SLUGS_LOOP)],
    "bank": [{"bank.py": code} for code in (_BANK_COPY, _BANK_UNDO, _BANK_HELPER)],
    "recent": [{"recent.py": code} for code in (_RECENT_ORDERED, _RECENT_CLOCK, _RECENT_LIST)],
    "table": [{"table.py": code} for code in (_TABLE_FORMAT, _TABLE_LOOP, _TABLE_COLUMNS)],
    "options": [{"options.py": code} for code in (_OPTIONS_ITER, _OPTIONS_CUT, _OPTIONS_REGEX)],
    "months": [{"months.py": code} for code in (_MONTHS_TRY, _MONTHS_STEP, _MONTHS_TABLE)],
}
