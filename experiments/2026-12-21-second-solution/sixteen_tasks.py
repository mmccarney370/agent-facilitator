"""Sixteen new tasks for the second-solution test. Each has four right answers and three wrong ones.

All of it was written before the method, or any model, saw a task. The faults follow the rule in the
README: `limit` is wrong at a boundary value, `branch` lacks a branch or merges two, and `kind` is
wrong for one kind of input only. Four of the `kind` faults hang. `FAULTS` says which is which.
"""

# ruff: noqa: E501 - the faults read better on one line
from __future__ import annotations

import sys
from pathlib import Path

sys.path[:0] = [
    str(Path(__file__).parents[1] / f"2026-12-21-{name}") for name in ("unseen-tasks", "examples")
]
from fresh_tasks import _keep, _swap, _task  # noqa: E402

from facilitator.verify.step import Requirement as R  # noqa: E402

# For each task, the requirement that each planted fault breaks.
FAULTS: dict[str, dict[str, str]] = {}
HANGS = {("runs", "R4"), ("clock", "R3"), ("wrap", "R3"), ("search", "R3")}
CONTROLS: dict[str, list[dict[str, str]]] = {}
TASKS = []


def _add(name, start, goal, requirements, test, right, others, limit, branch, kind):  # type: ignore[no-untyped-def]
    """Each fault is (requirement, its code)."""
    wrong = dict([limit, branch, kind])
    assert len(wrong) == 3, name
    FAULTS[name] = {"limit": limit[0], "branch": branch[0], "kind": kind[0]}
    CONTROLS[name] = [{f"{name}.py": code} for code in others]
    TASKS.append(_task(name, start, goal, requirements, test, right, wrong))


# 1 -----------------------------------------------------------------------------------------------
_SHIPPING = """def shipping(grams, express=False):
    if grams <= 0:
        raise ValueError("a parcel weighs something")
    if grams <= 500:
        cost = 300
    elif grams <= 2000:
        cost = 700
    else:
        cost = 700 + 100 * -(-(grams - 2000) // 500)
    return cost * 2 if express else cost
"""
_add(
    "shipping",
    None,
    "Create shipping.py with shipping(grams, express=False). It returns the price of a parcel in "
    "cents. Weights are whole numbers.",
    (
        R("R1", "Up to and including 500 grams costs 300. Up to and including 2000 costs 700."),
        R("R2", "Above 2000 grams it costs 700, plus 100 for every started 500 grams above 2000."),
        R("R3", "Express doubles the price."),
        R("R4", "A weight of 0 or less raises ValueError."),
    ),
    """
from shipping import shipping as s

class T(unittest.TestCase):
    def test_steps(self):
        self.assertEqual([s(1), s(500), s(501), s(2000)], [300, 300, 700, 700])
    def test_heavy(self):
        self.assertEqual([s(2001), s(2500), s(2501), s(9999)], [800, 800, 900, 2300])
    def test_express(self):
        self.assertEqual([s(100, True), s(2001, True), s(700, express=True)], [600, 1600, 1400])
    def test_nothing(self):
        for grams in (0, -5):
            with self.assertRaises(ValueError):
                s(grams)
""",
    _SHIPPING,
    (
        """import math


def shipping(grams, express=False):
    if grams < 1:
        raise ValueError(grams)
    base = 300 if grams < 501 else 700
    base += 100 * max(0, math.ceil((grams - 2000) / 500))
    return base * (1 + bool(express))
""",
        """STEPS = [(500, 300), (2000, 700)]


class TooLight(ValueError):
    pass


def shipping(grams, express=False):
    if not grams > 0:
        raise TooLight(grams)
    for limit, price in STEPS:
        if grams <= limit:
            break
    else:
        while limit < grams:
            limit += 500
            price += 100
    if express:
        price += price
    return price
""",
        """def shipping(grams, express=False):
    if express:
        return 2 * shipping(grams)
    if grams <= 0:
        raise ValueError
    if grams > 2000:
        steps, rest = divmod(grams - 2000, 500)
        return 700 + 100 * (steps + (rest > 0))
    return 700 if grams > 500 else 300
""",
    ),
    ("R1", _swap(_SHIPPING, ("grams <= 500", "grams < 500"))),
    ("R3", _swap(_SHIPPING, ("        cost = 700 + 100 *", "        return 700 + 100 *"))),
    ("R2", _swap(_SHIPPING, ("-(-(grams - 2000) // 500)", "((grams - 2000) // 500)"))),
)

# 2 -----------------------------------------------------------------------------------------------
_SPANS = """def merge(spans):
    merged = []
    for start, end in sorted(spans):
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return merged
"""
_add(
    "spans",
    None,
    "Create spans.py with merge(spans). A span is a list [start, end] of whole numbers, and its "
    "start is never after its end.",
    (
        R("R1", "Spans that overlap, or where one ends exactly where the next starts, become one."),
        R("R2", "A span that lies inside another one adds nothing."),
        R(
            "R3",
            "The spans may come in any order. The result is a list of [start, end] lists, in "
            "order of start.",
        ),
        R("R4", "The list that was given is not changed. No spans gives an empty list."),
    ),
    """
from spans import merge

class T(unittest.TestCase):
    def test_joined(self):
        self.assertEqual(merge([[1, 3], [2, 5], [7, 8]]), [[1, 5], [7, 8]])
        self.assertEqual(merge([[1, 3], [3, 5]]), [[1, 5]])
        self.assertEqual(merge([[1, 3], [4, 5]]), [[1, 3], [4, 5]])
    def test_inside(self):
        self.assertEqual(merge([[1, 9], [2, 3], [8, 9]]), [[1, 9]])
    def test_order(self):
        self.assertEqual(merge([[7, 8], [1, 3], [2, 5]]), [[1, 5], [7, 8]])
    def test_kept(self):
        given = [[3, 4], [1, 3]]
        merge(given)
        self.assertEqual(given, [[3, 4], [1, 3]])
        self.assertEqual(merge([]), [])
""",
    _SPANS,
    (
        """def merge(spans):
    rest = sorted(map(list, spans), reverse=True)
    out = []
    while rest:
        start, end = rest.pop()
        while rest and rest[-1][0] <= end:
            end = max(end, rest.pop()[1])
        out.append([start, end])
    return out
""",
        """def merge(spans):
    marks = sorted([(s, 0) for s, _ in spans] + [(e, 1) for _, e in spans])
    out, depth, begin = [], 0, None
    for place, closing in marks:
        if closing:
            depth -= 1
            if depth == 0:
                out.append([begin, place])
        else:
            if depth == 0:
                begin = place
            depth += 1
    return out
""",
        """def merge(spans):
    out = []
    for span in spans:
        low, high = span
        apart = []
        for a, b in out:
            if b < low or a > high:
                apart.append([a, b])
            else:
                low, high = min(a, low), max(b, high)
        out = apart + [[low, high]]
    return sorted(out)
""",
    ),
    ("R1", _swap(_SPANS, ("start <= merged[-1][1]", "start < merged[-1][1]"))),
    ("R2", _swap(_SPANS, ("max(merged[-1][1], end)", "end"))),
    ("R3", _swap(_SPANS, ("sorted(spans)", "spans"))),
)

# 3 -----------------------------------------------------------------------------------------------
_PAGES = """def pages(current, total):
    if not 1 <= current <= total:
        raise ValueError("no such page")
    shown = sorted(n for n in {1, total, current - 1, current, current + 1} if 1 <= n <= total)
    out = [1]
    for page in shown[1:]:
        if page - out[-1] == 2:
            out.append(page - 1)
        elif page - out[-1] > 2:
            out.append(None)
        out.append(page)
    return out
"""
_add(
    "pages",
    None,
    "Create pages.py with pages(current, total). It returns the list of page numbers to show under "
    "a list of results.",
    (
        R(
            "R1",
            "It shows the first page, the last page, the current page and the pages directly "
            "before and after it, in order and each once.",
        ),
        R("R2", "Where two or more pages in a row are left out, None stands in their place."),
        R("R3", "Where only one page would be left out, that page is shown instead of None."),
        R("R4", "It raises ValueError if current is not from 1 to total."),
    ),
    """
from pages import pages

class T(unittest.TestCase):
    def test_shown(self):
        self.assertEqual(pages(1, 1), [1])
        self.assertEqual(pages(2, 3), [1, 2, 3])
        self.assertEqual(pages(1, 2), [1, 2])
        self.assertEqual(pages(9, 9), [1, None, 8, 9])
    def test_gap(self):
        self.assertEqual(pages(10, 20), [1, None, 9, 10, 11, None, 20])
        self.assertEqual(pages(1, 9), [1, 2, None, 9])
        self.assertEqual(pages(5, 9), [1, None, 4, 5, 6, None, 9])
    def test_single(self):
        self.assertEqual(pages(4, 7), [1, 2, 3, 4, 5, 6, 7])
        self.assertEqual(pages(1, 4), [1, 2, 3, 4])
    def test_outside(self):
        for current, total in ((0, 5), (6, 5), (1, 0)):
            with self.assertRaises(ValueError):
                pages(current, total)
""",
    _PAGES,
    (
        """def pages(current, total):
    if current < 1 or current > total:
        raise ValueError(current)
    keep = [n == 1 or n == total or abs(n - current) < 2 for n in range(1, total + 1)]
    out, n = [], 0
    while n < total:
        if keep[n]:
            out.append(n + 1)
            n += 1
            continue
        end = keep.index(True, n)
        out.append(n + 1 if end - n == 1 else None)
        n = end
    return out
""",
        """def pages(current, total):
    if current not in range(1, total + 1):
        raise ValueError((current, total))
    low, high = max(1, current - 1), min(total, current + 1)
    left = list(range(1, low)) if low <= 3 else [1, None]
    right = list(range(high + 1, total + 1)) if total - high <= 2 else [None, total]
    return left + list(range(low, high + 1)) + right
""",
        """from itertools import groupby


def pages(current, total):
    if total < current or current <= 0:
        raise ValueError("current")

    def hidden(n):
        return 1 < n < total and not current - 1 <= n <= current + 1

    out = []
    for gone, group in groupby(range(1, total + 1), hidden):
        group = list(group)
        out += [None] if gone and len(group) > 1 else group
    return out
""",
    ),
    ("R4", _swap(_PAGES, ("1 <= current <= total:", "0 <= current <= total:"))),
    (
        "R3",
        _swap(
            _PAGES,
            (
                "        if page - out[-1] == 2:\n            out.append(page - 1)\n"
                "        elif page - out[-1] > 2:",
                "        if page - out[-1] >= 2:",
            ),
        ),
    ),
    (
        "R1",
        _swap(
            _PAGES,
            (
                "    shown = sorted(",
                "    if current == total > 1:\n        current += 1\n    shown = sorted(",
            ),
        ),
    ),
)

# 4 -----------------------------------------------------------------------------------------------
_RUNS = """def pack(text):
    out = ""
    start = 0
    for i in range(1, len(text) + 1):
        if i == len(text) or text[i] != text[start]:
            count = i - start
            out += (str(count) if count > 1 else "") + text[start]
            start = i
    return out


def unpack(text):
    out, i = "", 0
    while i < len(text):
        digits = ""
        while i < len(text) and text[i].isdigit():
            digits += text[i]
            i += 1
        if i == len(text):
            raise ValueError("a number with no letter")
        out += text[i] * int(digits or 1)
        i += 1
    return out
"""
_add(
    "runs",
    None,
    "Create runs.py with pack(text) and unpack(text). The text given to pack holds only letters.",
    (
        R(
            "R1",
            'pack writes each run of the same letter as its length and the letter, so "aaab" '
            'gives "3ab". A run of one is only the letter.',
        ),
        R("R2", "Capital and small letters are different letters."),
        R(
            "R3",
            "unpack turns everything that pack gives back into the text, also for runs of 10 "
            "or more.",
        ),
        R("R4", 'unpack raises ValueError if the text ends in a number, such as "a3".'),
    ),
    """
from runs import pack, unpack

class T(unittest.TestCase):
    def test_pack(self):
        self.assertEqual([pack("aaab"), pack("abb"), pack(""), pack("abc")],
                         ["3ab", "a2b", "", "abc"])
        self.assertEqual(pack("aa"), "2a")
    def test_case(self):
        self.assertEqual(pack("aAA"), "a2A")
    def test_back(self):
        for text in ("", "a", "aaab", "b" * 12 + "aA", "c" * 100, "z" * 10):
            self.assertEqual(unpack(pack(text)), text)
    def test_open(self):
        for text in ("a3", "7", "2a12"):
            with self.assertRaises(ValueError):
                unpack(text)
""",
    _RUNS,
    (
        """import re
from itertools import groupby


def pack(text):
    groups = ((letter, len(list(group))) for letter, group in groupby(text))
    return "".join(f"{n if n > 1 else ''}{letter}" for letter, n in groups)


def unpack(text):
    if re.search(r"[0-9]$", text):
        raise ValueError(text)
    return re.sub(r"(\\d+)(\\D)", lambda m: m[2] * int(m[1]), text)
""",
        """def pack(text):
    done = []
    for letter in text:
        if done and done[-1][0] == letter:
            done[-1][1] += 1
        else:
            done.append([letter, 1])
    return "".join(letter if n == 1 else str(n) + letter for letter, n in done)


def unpack(text):
    out, count = [], 0
    for sign in text:
        if sign in "0123456789":
            count = count * 10 + int(sign)
        else:
            out.append(sign * (count or 1))
            count = 0
    if count:
        raise ValueError("unfinished")
    return "".join(out)
""",
        """def pack(text):
    if not text:
        return ""
    rest = text.lstrip(text[0])
    size = len(text) - len(rest)
    return (str(size) if size - 1 else "") + text[0] + pack(rest)


def unpack(text):
    if not text:
        return ""
    body = text.lstrip("0123456789")
    if not body:
        raise ValueError("no letter after the number")
    number = text[: len(text) - len(body)]
    return body[0] * int(number or "1") + unpack(body[1:])
""",
    ),
    (
        "R1",
        _swap(
            _RUNS,
            ("count > 1", "count > 2"),
            ("+ text[start]\n", "+ text[start] * (1 + (count == 2))\n"),
        ),
    ),
    (
        "R3",
        _swap(
            _RUNS,
            (
                "        while i < len(text) and text[i].isdigit():",
                "        if i < len(text) and text[i].isdigit():",
            ),
        ),
    ),
    # Hangs: it waits for a letter that never comes.
    (
        "R4",
        _swap(
            _RUNS,
            (
                '            raise ValueError("a number with no letter")',
                "            i -= 1\n            continue",
            ),
        ),
    ),
)

# 5 -----------------------------------------------------------------------------------------------
_STOCK = """class Stock:
    def __init__(self):
        self._count = {}

    def add(self, item, number):
        self._count[item] = self._count.get(item, 0) + number

    def take(self, item, number):
        have = self._count.get(item, 0)
        if number > have:
            raise ValueError(f"only {have} left")
        self._count[item] = have - number

    def count(self, item):
        return self._count.get(item, 0)

    def low(self, limit):
        return sorted(item for item, number in self._count.items() if number < limit)
"""
_add(
    "stock",
    '''"""Keeps count of what is in store."""


class Stock:
    def __init__(self):
        self._count = {}

    def add(self, item, number):
        self._count[item] = self._count.get(item, 0) + number

    def take(self, item, number):
        self._count[item] -= number

    def count(self, item):
        return self._count[item]
''',
    "Improve the Stock class in stock.py. Numbers are whole and above 0.",
    (
        R(
            "R1",
            "take raises ValueError if there are not enough of the item, and then changes "
            "nothing. Taking all that is left is fine.",
        ),
        R("R2", "count gives 0 for an item that was never added."),
        R(
            "R3",
            "A new method low(limit) returns the names of the items with fewer than limit left, "
            "in alphabetical order. An item of which none are left is among them, one that was never "
            "added is not.",
        ),
        _keep("K1", "Adding an item again adds to its count."),
    ),
    """
from stock import Stock

def filled():
    s = Stock()
    s.add("pen", 5)
    s.add("cup", 2)
    s.add("pen", 1)
    return s

class T(unittest.TestCase):
    def test_take(self):
        s = filled()
        s.take("cup", 2)
        self.assertEqual(s.count("cup"), 0)
        with self.assertRaises(ValueError):
            s.take("pen", 7)
        self.assertEqual(s.count("pen"), 6)
        with self.assertRaises(ValueError):
            s.take("hat", 1)
    def test_unknown(self):
        self.assertEqual(filled().count("hat"), 0)
    def test_low(self):
        s = filled()
        self.assertEqual([s.low(2), s.low(3), s.low(7)], [[], ["cup"], ["cup", "pen"]])
        s.take("cup", 2)
        self.assertEqual(s.low(1), ["cup"])
        s.count("hat")
        self.assertEqual(s.low(1), ["cup"])
    def test_again(self):
        self.assertEqual(filled().count("pen"), 6)
""",
    _STOCK,
    (
        """from collections import Counter


class Stock:
    def __init__(self):
        self.held = Counter()

    def add(self, item, number):
        self.held[item] += number

    def take(self, item, number):
        if self.held[item] - number < 0:
            raise ValueError(item)
        self.held[item] -= number

    def count(self, item):
        return self.held[item]

    def low(self, limit):
        names = [item for item in self.held if self.held[item] < limit]
        names.sort()
        return names
""",
        """class NotEnough(ValueError):
    pass


class Stock:
    def __init__(self):
        self._items = {}

    def add(self, item, number):
        self._items.setdefault(item, []).extend([item] * number)

    def take(self, item, number):
        shelf = self._items.get(item, [])
        if len(shelf) < number:
            raise NotEnough(item)
        del shelf[:number]

    def count(self, item):
        return len(self._items.get(item, ()))

    def low(self, limit):
        return [name for name in sorted(self._items) if self.count(name) < limit]
""",
        """class Stock:
    def __init__(self):
        self._log = []

    def add(self, item, number):
        self._log.append((item, number))

    def take(self, item, number):
        if self.count(item) < number:
            raise ValueError("not enough")
        self._log.append((item, -number))

    def count(self, item):
        return sum(number for name, number in self._log if name == item)

    def low(self, limit):
        return sorted({name for name, _ in self._log if self.count(name) < limit})
""",
    ),
    ("R1", _swap(_STOCK, ("number > have", "number >= have"))),
    ("R2", _swap(_STOCK, ("return self._count.get(item, 0)\n", "return self._count[item]\n"))),
    ("R3", _swap(_STOCK, ("number < limit", "0 < number < limit"))),
)

# 6 -----------------------------------------------------------------------------------------------
_CLOCK = """def add_minutes(time, minutes):
    hours, mins = time.split(":")
    total = int(hours) * 60 + int(mins) + minutes
    while total >= 1440:
        total -= 1440
    while total < 0:
        total += 1440
    return f"{total // 60:02d}:{total % 60:02d}"
"""
_add(
    "clock",
    '''"""Sums with times of day, written as HH:MM on a 24-hour clock."""


def add_minutes(time, minutes):
    hours, mins = time.split(":")
    total = int(hours) * 60 + int(mins) + minutes
    return f"{total // 60}:{total % 60}"
''',
    "Fix add_minutes(time, minutes) in clock.py. It returns the time of day that many minutes "
    "later.",
    (
        R("R1", 'Hours and minutes always have two digits, such as "09:05".'),
        R("R2", 'After "23:59" comes "00:00", also when several days pass.'),
        R("R3", "A negative number of minutes goes back in time, also past midnight."),
        _keep(
            "K1",
            "With no change of day and two digits each, the result is as before: 30 minutes "
            'after "10:15" is "10:45".',
        ),
    ),
    """
from clock import add_minutes as a

class T(unittest.TestCase):
    def test_digits(self):
        self.assertEqual([a("09:00", 5), a("00:00", 0)], ["09:05", "00:00"])
    def test_midnight(self):
        self.assertEqual([a("23:59", 1), a("23:00", 120), a("12:00", 2880), a("12:00", 5000)],
                         ["00:00", "01:00", "12:00", "23:20"])
    def test_back(self):
        self.assertEqual([a("10:00", -30), a("00:10", -20), a("00:00", -1), a("05:00", -2880)],
                         ["09:30", "23:50", "23:59", "05:00"])
    def test_plain(self):
        self.assertEqual(a("10:15", 30), "10:45")
""",
    _CLOCK,
    (
        """def add_minutes(time, minutes):
    total = (int(time[:2]) * 60 + int(time[3:]) + minutes) % (24 * 60)
    return "%02d:%02d" % divmod(total, 60)
""",
        """from datetime import datetime, timedelta


def add_minutes(time, minutes):
    start = datetime.strptime("2001-06-15 " + time, "%Y-%m-%d %H:%M")
    return (start + timedelta(minutes=minutes)).strftime("%H:%M")
""",
        """def add_minutes(time, minutes):
    hours, mins = map(int, time.split(":"))
    carry, mins = divmod(mins + minutes, 60)
    hours = (hours + carry) % 24
    return str(hours).zfill(2) + ":" + str(mins).zfill(2)
""",
    ),
    ("R2", _swap(_CLOCK, ("total >= 1440", "total > 1440"))),
    ("R1", _swap(_CLOCK, ("{total // 60:02d}", "{total // 60}"))),
    # Hangs: it goes the wrong way, further from midnight each time.
    ("R3", _swap(_CLOCK, ("        total += 1440", "        total -= 1440"))),
)

# 7 -----------------------------------------------------------------------------------------------
_WRAP = """def wrap(text, width):
    words = text.split()
    lines = []
    while words:
        line = words.pop(0)
        while words and len(line) + 1 + len(words[0]) <= width:
            line += " " + words.pop(0)
        lines.append(line)
    return lines
"""
_add(
    "wrap",
    None,
    "Create wrap.py with wrap(text, width). It breaks a text into lines and returns them as a list.",
    (
        R(
            "R1",
            "It puts as many words on each line as fit in width characters, counting the "
            "spaces between them. A line may be exactly width long.",
        ),
        R(
            "R2",
            "Words on a line have one space between them, however many the text has. A line "
            "neither starts nor ends with a space.",
        ),
        R("R3", "A word longer than width gets a line of its own and is not cut."),
        R("R4", "A text without words gives an empty list."),
    ),
    """
from wrap import wrap

class T(unittest.TestCase):
    def test_fit(self):
        self.assertEqual(wrap("a bb ccc dd", 4), ["a bb", "ccc", "dd"])
        self.assertEqual(wrap("one two three", 7), ["one two", "three"])
        self.assertEqual(wrap("one two three", 100), ["one two three"])
    def test_spaces(self):
        self.assertEqual(wrap("  a   b  ", 5), ["a b"])
    def test_long(self):
        self.assertEqual(wrap("a longword b c", 4), ["a", "longword", "b c"])
        self.assertEqual(wrap("longword", 3), ["longword"])
    def test_empty(self):
        self.assertEqual([wrap("", 5), wrap("   ", 5)], [[], []])
""",
    _WRAP,
    (
        """def wrap(text, width):
    lines = []
    for word in text.split():
        if lines and len(lines[-1]) + len(word) < width:
            lines[-1] = f"{lines[-1]} {word}"
        else:
            lines.append(word)
    return lines
""",
        """import textwrap


def wrap(text, width):
    return textwrap.wrap(
        " ".join(text.split()), width, break_long_words=False, break_on_hyphens=False
    )
""",
        """def wrap(text, width):
    lines, line, size = [], [], -1
    for word in text.split():
        if line and size + 1 + len(word) > width:
            lines.append(" ".join(line))
            line, size = [], -1
        line.append(word)
        size += 1 + len(word)
    return lines + [" ".join(line)] if line else lines
""",
    ),
    ("R1", _swap(_WRAP, ("<= width", "< width"))),
    ("R2", _swap(_WRAP, ("text.split()", 'text.strip().split(" ") if text.strip() else []'))),
    # Hangs: a word that does not fit is put back again and again.
    (
        "R3",
        _swap(
            _WRAP,
            (
                "        line = words.pop(0)\n",
                "        line = words.pop(0)\n        if "
                "len(line) > width and len(words) > 0:\n            words.insert(0, line)\n"
                "            continue\n",
            ),
        ),
    ),
)

# 8 -----------------------------------------------------------------------------------------------
_VOTES = """def winner(ballots):
    names, count = {}, {}
    for ballot in ballots:
        name = ballot.strip()
        if not name:
            continue
        key = name.lower()
        names.setdefault(key, name)
        count[key] = count.get(key, 0) + 1
    for key, number in count.items():
        if number * 2 > sum(count.values()):
            return names[key]
    return None
"""
_add(
    "votes",
    None,
    "Create votes.py with winner(ballots). A ballot is the text that a voter wrote.",
    (
        R("R1", "It returns the name with more than half of the votes, or None if no name has."),
        R(
            "R2",
            "A ballot that is empty or has only spaces is not a vote, and does not count "
            "towards the total.",
        ),
        R(
            "R3",
            "Names that differ only in capitals, or in spaces at the start or end, are the "
            "same. The result is written as on the first such ballot, without those spaces.",
        ),
        R("R4", "No votes gives None."),
    ),
    """
from votes import winner

class T(unittest.TestCase):
    def test_majority(self):
        self.assertEqual(winner(["Ann", "Bob", "Ann"]), "Ann")
        self.assertIsNone(winner(["Ann", "Bob"]))
        self.assertIsNone(winner(["Ann", "Ann", "Bob", "Cy"]))
    def test_blank(self):
        self.assertEqual(winner(["Ann", "", "  ", "Bob", "Ann"]), "Ann")
        self.assertEqual(winner(["", "Bob", ""]), "Bob")
    def test_same(self):
        self.assertEqual(winner([" ann", "Bob", "ANN ", "Ann"]), "ann")
    def test_none(self):
        self.assertIsNone(winner([]))
        self.assertIsNone(winner([" "]))
""",
    _VOTES,
    (
        """from collections import Counter


def winner(ballots):
    votes = [ballot.strip() for ballot in ballots if ballot.strip()]
    if not votes:
        return None
    key, number = Counter(vote.casefold() for vote in votes).most_common(1)[0]
    if number <= len(votes) / 2:
        return None
    return next(vote for vote in votes if vote.casefold() == key)
""",
        """def winner(ballots):
    votes = [name for name in map(str.strip, ballots) if name]
    lower = [name.lower() for name in votes]
    for place, name in enumerate(lower):
        if lower.count(name) > len(lower) // 2:
            return votes[place]
""",
        """def winner(ballots):
    piles = {}
    total = 0
    for ballot in ballots:
        if ballot and not ballot.isspace():
            total += 1
            piles.setdefault(ballot.strip().upper(), []).append(ballot.strip())
    best = max(piles.values(), key=len, default=[])
    return best[0] if len(best) > total - len(best) else None
""",
    ),
    ("R1", _swap(_VOTES, ("number * 2 > sum", "number * 2 >= sum"))),
    ("R2", _swap(_VOTES, ("sum(count.values())", "len(ballots)"))),
    ("R3", _swap(_VOTES, ("names.setdefault(key, name)", "names[key] = name"))),
)

# 9 -----------------------------------------------------------------------------------------------
_VERSIONS = """def compare(a, b):
    def parts(version):
        numbers, _, early = version.partition("-")
        found = [int(n) for n in numbers.split(".")]
        while found and found[-1] == 0:
            found.pop()
        return found, not early

    left, right = parts(a), parts(b)
    return (left > right) - (left < right)
"""
_add(
    "versions",
    None,
    'Create versions.py with compare(a, b). A version is text such as "1.10.2", with one to four '
    'whole numbers. It may end in "-beta".',
    (
        R(
            "R1",
            "It returns 1 if a is newer, -1 if b is newer, and 0 if they are the same version.",
        ),
        R("R2", 'The parts count as numbers, so "1.10" is newer than "1.9".'),
        R("R3", 'Parts that are missing count as 0, so "1.2" and "1.2.0" are the same.'),
        R("R4", "A beta is older than the same version without it, and newer than any lower one."),
    ),
    """
from versions import compare as c

class T(unittest.TestCase):
    def test_order(self):
        self.assertEqual([c("2.0", "1.9"), c("1.2.3", "1.2.4"), c("3", "3")], [1, -1, 0])
    def test_numbers(self):
        self.assertEqual([c("1.10", "1.9"), c("1.9", "1.10"), c("10", "9.9")], [1, -1, 1])
    def test_missing(self):
        self.assertEqual([c("1.2", "1.2.0"), c("1.2", "1.2.1"), c("1", "1.0.0.0")], [0, -1, 0])
    def test_beta(self):
        self.assertEqual([c("1.2-beta", "1.2"), c("1.2", "1.2-beta"), c("1.2-beta", "1.1.9"),
                          c("1.2-beta", "1.2.0-beta"), c("1.2.0-beta", "1.2")], [-1, 1, 1, 0, -1])
""",
    _VERSIONS,
    (
        """def compare(a, b):
    def key(version):
        beta = version.endswith("-beta")
        numbers = [int(n) for n in version.removesuffix("-beta").split(".")]
        return numbers + [0] * (4 - len(numbers)) + [0 if beta else 1]

    if key(a) == key(b):
        return 0
    return 1 if key(a) > key(b) else -1
""",
        """from itertools import zip_longest


def compare(a, b):
    a, _, early_a = a.partition("-")
    b, _, early_b = b.partition("-")
    for x, y in zip_longest(a.split("."), b.split("."), fillvalue="0"):
        if int(x) != int(y):
            return 1 if int(x) > int(y) else -1
    return bool(early_b) - bool(early_a)
""",
        """def _value(version):
    main = version.split("-")[0].split(".")
    total = 0
    for place in range(4):
        total = total * 10**9 + (int(main[place]) if place < len(main) else 0)
    return total * 2 - ("-" in version)


def compare(a, b):
    gap = _value(a) - _value(b)
    return gap and gap // abs(gap)
""",
    ),
    (
        "R3",
        _swap(
            _VERSIONS, ("        while found and found[-1] == 0:\n            found.pop()\n", "")
        ),
    ),
    ("R4", _swap(_VERSIONS, ("return found, not early", "return found, True"))),
    (
        "R2",
        _swap(
            _VERSIONS, ("[int(n) for n in", "[n for n in"), ("found[-1] == 0", 'found[-1] == "0"')
        ),
    ),
)

# 10 ----------------------------------------------------------------------------------------------
_EDITOR = """class Editor:
    def __init__(self):
        self.text = ""
        self._past = []
        self._future = []

    def type(self, more):
        if not more:
            return
        self._past = [*self._past, self.text][-5:]
        self._future = []
        self.text += more

    def undo(self):
        if self._past:
            self._future.append(self.text)
            self.text = self._past.pop()

    def redo(self):
        if self._future:
            self._past.append(self.text)
            self.text = self._future.pop()
"""
_add(
    "editor",
    '''"""A small text editor with undo."""


class Editor:
    def __init__(self):
        self.text = ""
        self._past = []

    def type(self, more):
        self._past.append(self.text)
        self.text += more

    def undo(self):
        self.text = self._past.pop()
''',
    "Improve the Editor class in editor.py. Its text is in the attribute text.",
    (
        R(
            "R1",
            "undo does nothing when there is nothing to undo. At most the last 5 changes can "
            "be undone.",
        ),
        R(
            "R2",
            "A new method redo() brings back what undo took away, one change at a time. It does "
            "nothing when there is nothing to bring back.",
        ),
        R("R3", "After typing something new, redo no longer brings back what was undone before."),
        R(
            "R4",
            "Typing an empty text is not a change: it cannot be undone, and does not affect redo.",
        ),
        _keep("K1", "type adds to the end of the text, and undo takes back the last change."),
    ),
    """
from editor import Editor

def typed(*parts):
    e = Editor()
    for part in parts:
        e.type(part)
    return e

class T(unittest.TestCase):
    def test_limit(self):
        e = Editor()
        e.undo()
        self.assertEqual(e.text, "")
        e = typed(*"abcdefg")
        for _ in range(9):
            e.undo()
        self.assertEqual(e.text, "ab")
        e = typed(*"abcde")
        for _ in range(5):
            e.undo()
        self.assertEqual(e.text, "")
    def test_redo(self):
        e = typed("a", "b", "c")
        e.redo()
        self.assertEqual(e.text, "abc")
        e.undo(); e.undo(); e.redo()
        self.assertEqual(e.text, "ab")
        e.redo(); e.redo()
        self.assertEqual(e.text, "abc")
        e.undo()
        self.assertEqual(e.text, "ab")
    def test_new(self):
        e = typed("a", "b")
        e.undo(); e.type("c"); e.redo()
        self.assertEqual(e.text, "ac")
    def test_empty(self):
        e = typed("a", "b", "")
        e.undo()
        self.assertEqual(e.text, "a")
        e.type(""); e.redo()
        self.assertEqual(e.text, "ab")
""",
    _EDITOR,
    (
        """from collections import deque


class Editor:
    def __init__(self):
        self._undo = deque(maxlen=5)
        self._redo = []
        self.text = ""

    def type(self, more):
        if more:
            self._undo.append(more)
            self._redo.clear()
            self.text += more

    def undo(self):
        if not self._undo:
            return
        last = self._undo.pop()
        self._redo.append(last)
        self.text = self.text[: -len(last)]

    def redo(self):
        if self._redo:
            again = self._redo.pop()
            self._undo.append(again)
            self.text += again
""",
        """class Editor:
    def __init__(self):
        self._states = [""]
        self._at = 0

    @property
    def text(self):
        return self._states[self._at]

    def type(self, more):
        if more == "":
            return
        kept = self._states[: self._at + 1] + [self.text + more]
        self._states = kept[-6:]
        self._at = len(self._states) - 1

    def undo(self):
        self._at = max(0, self._at - 1)

    def redo(self):
        self._at = min(len(self._states) - 1, self._at + 1)
""",
        """class Editor:
    def __init__(self):
        self._parts = []
        self._undone = []
        self._fixed = ""

    @property
    def text(self):
        return self._fixed + "".join(self._parts)

    def type(self, more):
        if not more:
            return
        self._undone = []
        self._parts.append(more)
        while len(self._parts) > 5:
            self._fixed += self._parts.pop(0)

    def undo(self):
        if self._parts:
            self._undone.insert(0, self._parts.pop())

    def redo(self):
        if self._undone:
            self._parts.append(self._undone.pop(0))
""",
    ),
    ("R1", _swap(_EDITOR, ("[-5:]", "[-4:]"))),
    (
        "R3",
        _swap(
            _EDITOR,
            ("        self._future = []\n        self.text += more", "        self.text += more"),
        ),
    ),
    ("R4", _swap(_EDITOR, ("        if not more:\n            return\n", ""))),
)

# 11 ----------------------------------------------------------------------------------------------
_COINS = """def change(amount, coins):
    best = {0: []}
    for total in range(1, amount + 1):
        options = [best[total - c] + [c] for c in coins if best.get(total - c) is not None]
        best[total] = min(options, key=len, default=None)
    found = best[amount]
    return None if found is None else sorted(found, reverse=True)
"""
_add(
    "coins",
    None,
    "Create coins.py with change(amount, coins). coins lists the values that exist, whole numbers "
    "above 0, and there are plenty of each. amount is 0 or more and at most 200.",
    (
        R("R1", "It returns a list of coins that add up to amount, the largest first."),
        R(
            "R2",
            "It uses as few coins as possible, also where taking the largest coin first does not.",
        ),
        R("R3", "It returns None if the amount cannot be made."),
        R("R4", "An amount of 0 gives an empty list."),
    ),
    """
from coins import change

class T(unittest.TestCase):
    def test_sum(self):
        self.assertEqual(change(8, [1, 5]), [5, 1, 1, 1])
        self.assertEqual(change(5, [1, 5]), [5])
    def test_few(self):
        self.assertEqual(change(6, [1, 3, 4]), [3, 3])
        self.assertEqual(change(30, [25, 10, 1]), [10, 10, 10])
    def test_impossible(self):
        self.assertIsNone(change(3, [2]))
        self.assertIsNone(change(1, []))
        self.assertEqual(change(6, [4, 3]), [3, 3])
    def test_zero(self):
        self.assertEqual([change(0, [2]), change(0, [])], [[], []])
""",
    _COINS,
    (
        """from functools import lru_cache


def change(amount, coins):
    @lru_cache(None)
    def fewest(rest):
        if rest == 0:
            return ()
        found = None
        for coin in coins:
            if coin <= rest:
                more = fewest(rest - coin)
                if more is not None and (found is None or len(more) + 1 < len(found)):
                    found = (coin, *more)
        return found

    result = fewest(amount)
    return result if result is None else sorted(result)[::-1]
""",
        """def change(amount, coins):
    seen, layer = {0}, [[]]
    while layer:
        following = []
        for used in layer:
            if sum(used) == amount:
                return sorted(used, reverse=True)
            for coin in coins:
                total = sum(used) + coin
                if total <= amount and total not in seen:
                    seen.add(total)
                    following.append(used + [coin])
        layer = following
    return None
""",
        """def change(amount, coins):
    far = amount + 1
    count, last = [0] + [far] * amount, [0] * (amount + 1)
    for coin in set(coins):
        for total in range(coin, amount + 1):
            if count[total - coin] + 1 < count[total]:
                count[total], last[total] = count[total - coin] + 1, coin
    if count[amount] == far:
        return None
    out = []
    while amount:
        out.append(last[amount])
        amount -= last[amount]
    out.sort(key=lambda coin: -coin)
    return out
""",
    ),
    (
        "R4",
        _swap(
            _COINS,
            (
                "    found = best[amount]\n    return None if found is None",
                "    found = best[amount]\n    return None if not found",
            ),
        ),
    ),
    (
        "R3",
        _swap(
            _COINS,
            (
                "    found = best[amount]\n",
                "    found = best[amount]\n    while found "
                "is None:\n        amount -= 1\n        found = best[amount]\n",
            ),
        ),
    ),
    (
        "R2",
        """def change(amount, coins):
    def fill(rest, usable):
        if rest == 0:
            return []
        for place, coin in enumerate(usable):
            if coin <= rest:
                more = fill(rest - coin, usable[place:])
                if more is not None:
                    return [coin] + more
        return None

    return fill(amount, sorted(set(coins), reverse=True))
""",
    ),
)

# 12 ----------------------------------------------------------------------------------------------
_GRADES = """def grade(points, maximum):
    if maximum <= 0 or not 0 <= points <= maximum:
        raise ValueError("points must be from 0 to maximum")
    for letter, least in (("A", 90), ("B", 75), ("C", 50)):
        if points * 100 >= least * maximum:
            return letter
    return "F"
"""
_add(
    "grades",
    '''"""Turns exam points into grades."""


def grade(points, maximum):
    percent = round(points / maximum * 100)
    if percent > 90:
        return "A"
    if percent > 50:
        return "C"
    return "F"
''',
    "Fix grade(points, maximum) in grades.py. Both are whole numbers.",
    (
        R(
            "R1",
            "From 90 percent of the maximum the grade is A, from 75 percent B, and from 50 "
            "percent C. Exactly that percentage is enough.",
        ),
        R("R2", "The percentage is not rounded, so 179 of 200 points is a B."),
        R(
            "R3",
            "It raises ValueError if points is below 0 or above maximum, or maximum is not "
            "above 0.",
        ),
        _keep("K1", "Below 50 percent the grade is F."),
    ),
    """
from grades import grade as g

class T(unittest.TestCase):
    def test_limits(self):
        self.assertEqual([g(90, 100), g(75, 100), g(50, 100), g(100, 100), g(15, 20)],
                         ["A", "B", "C", "A", "B"])
    def test_exact(self):
        self.assertEqual([g(179, 200), g(149, 200), g(99, 200), g(899, 1000)], ["B", "C", "F", "B"])
    def test_outside(self):
        for points, maximum in ((-1, 10), (11, 10), (0, 0), (0, -5)):
            with self.assertRaises(ValueError):
                g(points, maximum)
    def test_low(self):
        self.assertEqual([g(0, 10), g(4, 10)], ["F", "F"])
""",
    _GRADES,
    (
        """from fractions import Fraction


def grade(points, maximum):
    if maximum < 1 or points < 0 or points > maximum:
        raise ValueError((points, maximum))
    share = Fraction(points, maximum)
    if share >= Fraction(9, 10):
        return "A"
    if share >= Fraction(3, 4):
        return "B"
    return "C" if share >= Fraction(1, 2) else "F"
""",
        """class BadPoints(ValueError):
    pass


def grade(points, maximum):
    if maximum <= 0:
        raise BadPoints(maximum)
    if points not in range(maximum + 1):
        raise BadPoints(points)
    percent = points * 100 // maximum
    return "FCBA"[(percent >= 50) + (percent >= 75) + (percent >= 90)]
""",
        """from bisect import bisect_right


def grade(points, maximum):
    if points < 0 or maximum < max(points, 1):
        raise ValueError("out of range")
    return "FCBA"[bisect_right([maximum * n for n in (50, 75, 90)], points * 100)]
""",
    ),
    ("R1", _swap(_GRADES, ("points * 100 >= least * maximum", "points * 100 > least * maximum"))),
    ("R3", _swap(_GRADES, ("not 0 <= points <= maximum", "points < 0"))),
    (
        "R2",
        _swap(
            _GRADES, ("points * 100 >= least * maximum", "round(points * 100 / maximum) >= least")
        ),
    ),
)

# 13 ----------------------------------------------------------------------------------------------
_CACHE = """class Cache:
    def __init__(self, size):
        self.size = size
        self._held = {}

    def get(self, key):
        if key not in self._held:
            return None
        self._held[key] = self._held.pop(key)
        return self._held[key]

    def put(self, key, value):
        self._held.pop(key, None)
        self._held[key] = value
        if len(self._held) > self.size:
            del self._held[next(iter(self._held))]
"""
_add(
    "cache",
    '''"""Remembers a few values."""


class Cache:
    def __init__(self, size):
        self.size = size
        self._held = {}

    def get(self, key):
        return self._held.get(key)

    def put(self, key, value):
        self._held[key] = value
''',
    "Improve the Cache class in cache.py. size is a whole number above 0.",
    (
        R(
            "R1",
            "It holds at most size values. When a new key does not fit, the key that was used "
            "longest ago is forgotten.",
        ),
        R("R2", "Both put and a get that finds its key count as using that key."),
        R(
            "R3",
            "put with a key that is already held replaces its value, and nothing is forgotten.",
        ),
        _keep(
            "K1", "get gives the value that was last put for the key, or None if it is not held."
        ),
    ),
    """
from cache import Cache

def filled(size, *keys):
    c = Cache(size)
    for key in keys:
        c.put(key, key * 2)
    return c

def held(c, keys):
    return [key for key in keys if c.get(key) is not None]

class T(unittest.TestCase):
    def test_size(self):
        self.assertEqual(held(filled(2, "a", "b"), "ab"), ["a", "b"])
        self.assertEqual(held(filled(2, "a", "b", "c"), "abc"), ["b", "c"])
        self.assertEqual(held(filled(1, "a", "b"), "ab"), ["b"])
    def test_use(self):
        c = filled(2, "a", "b")
        c.get("a")
        c.put("c", 1)
        self.assertEqual(held(c, "abc"), ["a", "c"])
        self.assertEqual(held(filled(2, "a", "b", "a", "c"), "abc"), ["a", "c"])
    def test_replace(self):
        c = filled(2, "a", "b")
        c.put("b", 9)
        self.assertEqual([c.get("a"), c.get("b")], ["aa", 9])
    def test_get(self):
        self.assertEqual([filled(2, "a").get("a"), Cache(2).get("a")], ["aa", None])
""",
    _CACHE,
    (
        """from collections import OrderedDict


class Cache:
    def __init__(self, size):
        self.size = size
        self.held = OrderedDict()

    def get(self, key):
        if key in self.held:
            self.held.move_to_end(key)
            return self.held[key]
        return None

    def put(self, key, value):
        if key not in self.held and len(self.held) == self.size:
            self.held.popitem(last=False)
        self.held[key] = value
        self.held.move_to_end(key)
""",
        """class Cache:
    def __init__(self, size):
        self.size, self.now = size, 0
        self.values, self.used = {}, {}

    def _use(self, key):
        self.now += 1
        self.used[key] = self.now

    def get(self, key):
        if key in self.values:
            self._use(key)
        return self.values.get(key)

    def put(self, key, value):
        self.values[key] = value
        self._use(key)
        if len(self.values) > self.size:
            oldest = min(self.used, key=self.used.get)
            del self.values[oldest], self.used[oldest]
""",
        """class Cache:
    def __init__(self, size):
        self.size = size
        self.rows = []

    def get(self, key):
        for place, (known, value) in enumerate(self.rows):
            if known == key:
                self.rows.append(self.rows.pop(place))
                return value

    def put(self, key, value):
        rest = [row for row in self.rows if row[0] != key]
        self.rows = (rest + [(key, value)])[-self.size :]
""",
    ),
    ("R1", _swap(_CACHE, ("len(self._held) > self.size", "len(self._held) >= self.size"))),
    ("R2", _swap(_CACHE, ("        self._held[key] = self._held.pop(key)\n", ""))),
    (
        "R3",
        _swap(
            _CACHE,
            (
                "        self._held.pop(key, None)\n        self._held[key] = value\n"
                "        if len(self._held) > self.size:\n            del "
                "self._held[next(iter(self._held))]\n",
                "        if len(self._held) >= self.size:\n            del "
                "self._held[next(iter(self._held))]\n        self._held.pop(key, None)\n"
                "        self._held[key] = value\n",
            ),
        ),
    ),
)

# 14 ----------------------------------------------------------------------------------------------
_DATES = """def days_in(year, month):
    if month == 2:
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        return 29 if leap else 28
    return 30 if month in (4, 6, 9, 11) else 31


def next_day(year, month, day):
    if day < days_in(year, month):
        return (year, month, day + 1)
    if month < 12:
        return (year, month + 1, 1)
    return (year + 1, 1, 1)
"""
_add(
    "dates",
    None,
    "Create dates.py with days_in(year, month) and next_day(year, month, day). They are only called "
    "with dates that exist, from the year 1600 to 2999.",
    (
        R("R1", "days_in gives the number of days in the month."),
        R(
            "R2",
            "February has 29 days in a leap year. A year is a leap year if 4 divides it, except "
            "that a year that 100 divides is one only if 400 divides it.",
        ),
        R("R3", "next_day returns the date after the given one as a tuple (year, month, day)."),
        R("R4", "The day after the last day of a year is the first of January of the next year."),
    ),
    """
from dates import days_in, next_day

class T(unittest.TestCase):
    def test_months(self):
        self.assertEqual([days_in(2023, m) for m in range(1, 13)],
                         [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])
    def test_leap(self):
        self.assertEqual([days_in(y, 2) for y in (2024, 1900, 2000, 2100, 2400)],
                         [29, 28, 29, 28, 29])
    def test_next(self):
        self.assertEqual(next_day(2023, 5, 9), (2023, 5, 10))
        self.assertEqual(next_day(2023, 4, 30), (2023, 5, 1))
        self.assertEqual(next_day(2023, 1, 30), (2023, 1, 31))
        self.assertEqual(next_day(2024, 2, 28), (2024, 2, 29))
    def test_year(self):
        self.assertEqual(next_day(2023, 12, 31), (2024, 1, 1))
""",
    _DATES,
    (
        """import calendar
import datetime


def days_in(year, month):
    return calendar.monthrange(year, month)[1]


def next_day(year, month, day):
    after = datetime.date(year, month, day) + datetime.timedelta(1)
    return after.year, after.month, after.day
""",
        """DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def _leap(year):
    if year % 100 == 0:
        year //= 100
    return year % 4 == 0


def days_in(year, month):
    return DAYS[month - 1] + (month == 2 and _leap(year))


def next_day(year, month, day):
    day += 1
    if day > days_in(year, month):
        day, month = 1, month + 1
    if month > 12:
        month, year = 1, year + 1
    return year, month, day
""",
        """def days_in(year, month):
    if month != 2:
        return 30 + (month + month // 8) % 2
    if not year % 400:
        return 29
    if not year % 100:
        return 28
    return 28 if year % 4 else 29


def next_day(year, month, day):
    if day != days_in(year, month):
        return year, month, day + 1
    carry, month = divmod(month, 12)
    return year + carry, month + 1, 1
""",
    ),
    ("R3", _swap(_DATES, ("day < days_in(year, month)", "day < min(30, days_in(year, month))"))),
    ("R4", _swap(_DATES, ("    return (year + 1, 1, 1)", "    return (year, 1, 1)"))),
    ("R2", _swap(_DATES, (" and (year % 100 != 0 or year % 400 == 0)", ""))),
)

# 15 ----------------------------------------------------------------------------------------------
_SEARCH = """def find(items, target):
    low, high = 0, len(items)
    while low < high:
        middle = (low + high) // 2
        if items[middle] < target:
            low = middle + 1
        else:
            high = middle
    if low < len(items) and items[low] == target:
        return low
    return -1
"""
_add(
    "search",
    None,
    "Create search.py with find(items, target). items is a list of whole numbers in rising order, "
    "and numbers may repeat.",
    (
        R("R1", "It returns the place of target in the list, where the first place is 0."),
        R("R2", "If target is there more than once, it returns the first of its places."),
        R("R3", "It returns -1 if target is not in the list."),
        R("R4", "The first and the last number are found too. An empty list gives -1."),
    ),
    """
from search import find

class T(unittest.TestCase):
    def test_place(self):
        self.assertEqual([find([1, 4, 6, 9], n) for n in (4, 6)], [1, 2])
    def test_repeat(self):
        self.assertEqual(find([2, 2, 2, 3], 2), 0)
        self.assertEqual(find([1, 5, 5, 5, 5], 5), 1)
    def test_missing(self):
        self.assertEqual([find([1, 4, 6], n) for n in (0, 5, 7)], [-1, -1, -1])
    def test_ends(self):
        self.assertEqual([find([1, 4, 6], 1), find([1, 4, 6], 6), find([3], 3)], [0, 2, 0])
        self.assertEqual(find([], 3), -1)
""",
    _SEARCH,
    (
        """from bisect import bisect_left


def find(items, target):
    place = bisect_left(items, target)
    return place if items[place : place + 1] == [target] else -1
""",
        """def find(items, target):
    try:
        return items.index(target)
    except ValueError:
        return -1
""",
        """def find(items, target):
    low, high, found = 0, len(items) - 1, -1
    while low <= high:
        middle = low + (high - low) // 2
        if items[middle] == target:
            found = middle
        if items[middle] >= target:
            high = middle - 1
        else:
            low = middle + 1
    return found
""",
    ),
    (
        "R4",
        _swap(
            _SEARCH,
            ("low, high = 0, len(items)\n", "low, high = 0, len(items) - 1\n"),
            ("low < len(items) and", "low < len(items) - 1 and"),
        ),
    ),
    (
        "R2",
        """def find(items, target):
    low, high = 0, len(items) - 1
    while low <= high:
        middle = (low + high) // 2
        if items[middle] == target:
            return middle
        if items[middle] < target:
            low = middle + 1
        else:
            high = middle - 1
    return -1
""",
    ),
    # Hangs: it looks ever further for a number that is not below the target.
    (
        "R3",
        """def find(items, target):
    if not items:
        return -1
    high = 1
    while items[min(high, len(items)) - 1] < target:
        high *= 2
    low, high = 0, min(high, len(items))
    while low < high:
        middle = (low + high) // 2
        if items[middle] < target:
            low = middle + 1
        else:
            high = middle
    return low if items[low] == target else -1
""",
    ),
)

# 16 ----------------------------------------------------------------------------------------------
_FIELDS = """def split_line(line):
    fields, field, quoted, i = [], "", False, 0
    while i < len(line):
        sign = line[i]
        if quoted and sign == '"' and line[i + 1 : i + 2] == '"':
            field += '"'
            i += 1
        elif sign == '"':
            quoted = not quoted
        elif sign == "," and not quoted:
            fields.append(field)
            field = ""
        else:
            field += sign
        i += 1
    if quoted:
        raise ValueError("a quote is not closed")
    return fields + [field]
"""
_add(
    "fields",
    None,
    "Create fields.py with split_line(line). It splits one line of comma-separated text into a list "
    "of fields. A field is either plain, without any quote, or it starts and ends with a double "
    "quote.",
    (
        R(
            "R1",
            "Commas separate the fields. A field may be empty, also the first and the last, so "
            "an empty line gives one empty field. Spaces are kept.",
        ),
        R(
            "R2",
            "In a field in double quotes, a comma is part of the field. The quotes around it "
            "are left out of the result.",
        ),
        R("R3", "Two double quotes next to each other inside a quoted field stand for one."),
        R("R4", "It raises ValueError if the closing quote of a field is missing."),
    ),
    """
from fields import split_line as s

class T(unittest.TestCase):
    def test_plain(self):
        self.assertEqual([s("a,b"), s(""), s(","), s("a,"), s(" a ,b")],
                         [["a", "b"], [""], ["", ""], ["a", ""], [" a ", "b"]])
    def test_quoted(self):
        self.assertEqual(s('a,"b,c",d'), ["a", "b,c", "d"])
        self.assertEqual(s('""'), [""])
    def test_double(self):
        self.assertEqual(s('"say ""hi""\",x'), ['say "hi"', "x"])
        self.assertEqual(s('\"\"\"\"'), ['"'])
    def test_open(self):
        for line in ('"a', 'a,"b,c', '"a""'):
            with self.assertRaises(ValueError):
                s(line)
""",
    _FIELDS,
    (
        """import csv


def split_line(line):
    if line.count('"') % 2:
        raise ValueError("unbalanced quotes")
    return next(csv.reader([line])) if line else [""]
""",
        """import re

_FIELD = re.compile(r'"((?:[^"]|"")*)"(?=,|$)|([^",]*)(?=,|$)')


def split_line(line):
    out, at = [], 0
    while True:
        found = _FIELD.match(line, at)
        if not found:
            raise ValueError(line)
        out.append(found[2] if found[1] is None else found[1].replace('""', '"'))
        at = found.end() + 1
        if at > len(line):
            return out
""",
        """def split_line(line):
    fields = []
    for piece in line.split(","):
        if fields and fields[-1].count('"') % 2:
            fields[-1] += "," + piece
        else:
            fields.append(piece)
    if fields[-1].count('"') % 2:
        raise ValueError("open quote")
    return [f[1:-1].replace('""', '"') if f[:1] == '"' else f for f in fields]
""",
    ),
    (
        "R1",
        _swap(
            _FIELDS,
            (
                "    return fields + [field]",
                "    return fields + [field] if field or not fields else fields",
            ),
        ),
    ),
    (
        "R4",
        _swap(_FIELDS, ('    if quoted:\n        raise ValueError("a quote is not closed")\n', "")),
    ),
    (
        "R3",
        _swap(_FIELDS, ("            field += '\"'\n            i += 1\n", "            i += 1\n")),
    ),
)
