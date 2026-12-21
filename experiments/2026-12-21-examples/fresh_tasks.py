"""Eight fresh tasks. Each has four right answers, three wrong ones and hidden tests.

All of it was written before any model saw the tasks. The right answers are built in different ways.
Several tasks need setting up before a check makes sense, because that is where models went wrong.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1] / "2026-12-21-unseen-tasks"))
from unseen import Unseen

from facilitator.verify.step import Requirement, Step


def _keep(id: str, text: str) -> Requirement:
    return Requirement(id, text, unchanged=True)


def _swap(code: str, *pairs: tuple[str, str]) -> str:
    for old, new in pairs:
        assert code.count(old) == 1, old
        code = code.replace(old, new)
    return code


_JOBS = '''"""A list of jobs to do, the most important first."""


class Jobs:
    def __init__(self):
        self._jobs = []

    def add(self, name, priority):
        self._jobs.append((priority, name))

    def next(self):
        self._jobs.sort()
        return self._jobs.pop()[1]

    def waiting(self):
        return len(self._jobs)
'''
_JOBS_RIGHT = """class Jobs:
    def __init__(self):
        self._jobs = []

    def add(self, name, priority):
        for i, (_, known) in enumerate(self._jobs):
            if known == name:
                self._jobs[i] = (priority, name)
                return
        self._jobs.append((priority, name))

    def next(self):
        if not self._jobs:
            return None
        best = max(self._jobs, key=lambda job: job[0])
        self._jobs.remove(best)
        return best[1]

    def waiting(self):
        return len(self._jobs)
"""
_JOBS_DICT = """class Jobs:
    def __init__(self):
        self._priority = {}

    def add(self, name, priority):
        self._priority[name] = priority

    def next(self):
        if self._priority:
            name = max(self._priority, key=self._priority.get)
            del self._priority[name]
            return name

    def waiting(self):
        return len(self._priority)
"""
_JOBS_HEAP = """import heapq


class Jobs:
    def __init__(self):
        self._heap = []
        self._order = {}
        self._count = 0

    def add(self, name, priority):
        if name in self._order:
            self._heap = [entry for entry in self._heap if entry[2] != name]
            heapq.heapify(self._heap)
        else:
            self._order[name] = self._count
            self._count += 1
        heapq.heappush(self._heap, (-priority, self._order[name], name))

    def next(self):
        if not self._heap:
            return None
        name = heapq.heappop(self._heap)[2]
        del self._order[name]
        return name

    def waiting(self):
        return len(self._heap)
"""
_JOBS_SORT = """class Jobs:
    def __init__(self):
        self.items = []

    def add(self, name, priority):
        same = [item for item in self.items if item["name"] == name]
        if same:
            same[0]["priority"] = priority
        else:
            self.items.append({"name": name, "priority": priority})

    def next(self):
        ranked = sorted(self.items, key=lambda item: -item["priority"])
        if len(ranked) == 0:
            return None
        self.items = [item for item in self.items if item is not ranked[0]]
        return ranked[0]["name"]

    def waiting(self):
        return len(self.items)
"""

_SPLIT_RIGHT = """def split_bill(cents, people):
    if people < 1:
        raise ValueError("nobody to pay")
    share, left = divmod(cents, people)
    return [share + 1] * left + [share] * (people - left)
"""
_SPLIT = '''"""Splits a bill, in whole cents."""


def split_bill(cents, people):
    if people < 1:
        raise ValueError("nobody to pay")
    return [cents / people] * people
'''
_SPLIT_LOOP = """def split_bill(cents, people):
    if not people >= 1:
        raise ValueError(people)
    shares = [0] * people
    whole = cents // people
    extra = cents - whole * people
    for i in range(people):
        shares[i] = whole + (1 if i < extra else 0)
    return shares
"""
_SPLIT_CEIL = """def split_bill(cents, people):
    if people <= 0:
        raise ValueError("people must be positive")
    shares = []
    while people:
        share = -(-cents // people)
        shares.append(share)
        cents -= share
        people -= 1
    return shares
"""
_SPLIT_SORT = """def split_bill(cents, people):
    if people < 1:
        raise ValueError
    return sorted(((cents + i) // people for i in range(people)), reverse=True)
"""

_TREE = '''"""Turns nested settings into flat ones."""


def flatten(settings):
    flat = {}
    for key, value in settings.items():
        if isinstance(value, dict):
            flat.update(flatten(value))
        else:
            flat[key] = value
    return flat
'''
_TREE_RIGHT = """def flatten(settings):
    flat = {}
    for key, value in settings.items():
        if isinstance(value, dict) and value:
            for inner, item in flatten(value).items():
                flat[f"{key}.{inner}"] = item
        else:
            flat[key] = value
    return flat
"""
_TREE_PREFIX = """def flatten(settings, prefix=""):
    flat = {}
    for key, value in settings.items():
        if isinstance(value, dict) and len(value) > 0:
            flat |= flatten(value, prefix + key + ".")
        else:
            flat[prefix + key] = value
    return flat
"""
_TREE_STACK = """def flatten(settings):
    flat = {}
    todo = [((key,), value) for key, value in settings.items()]
    while todo:
        path, value = todo.pop(0)
        if value and isinstance(value, dict):
            todo = [((*path, key), item) for key, item in value.items()] + todo
        else:
            flat[".".join(path)] = value
    return flat
"""
_TREE_YIELD = """def _walk(settings):
    for key, value in settings.items():
        if not isinstance(value, dict) or value == {}:
            yield key, value
            continue
        for inner, item in _walk(value):
            yield key + "." + inner, item


def flatten(settings):
    return dict(_walk(settings))
"""

_LIMITER = '''"""Limits how often something may happen. Times are in seconds."""


class Limiter:
    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self._count = 0

    def allow(self, now):
        self._count += 1
        return self._count <= self.limit
'''
_LIMITER_RIGHT = """class Limiter:
    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self._times = []

    def allow(self, now):
        self._times = [t for t in self._times if now - t < self.window]
        if len(self._times) >= self.limit:
            return False
        self._times.append(now)
        return True
"""
_LIMITER_DEQUE = """from collections import deque


class Limiter:
    def __init__(self, limit, window):
        self.limit, self.window = limit, window
        self.recent = deque()

    def allow(self, now):
        while self.recent and self.recent[0] <= now - self.window:
            self.recent.popleft()
        allowed = len(self.recent) < self.limit
        if allowed:
            self.recent.append(now)
        return allowed
"""
_LIMITER_SUM = """class Limiter:
    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self.log = []

    def allow(self, now):
        used = sum(1 for then in self.log if then + self.window > now)
        if used < self.limit:
            self.log.append(now)
            return True
        return False
"""
_LIMITER_LAST = """class Limiter:
    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self.allowed = []

    def allow(self, now):
        if self.limit < 1:
            return False
        last = self.allowed[-self.limit :]
        if len(last) == self.limit and now - last[0] < self.window:
            return False
        self.allowed.append(now)
        return True
"""

_ROMAN_RIGHT = """PARTS = [
    (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"), (90, "XC"), (50, "L"),
    (40, "XL"), (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
]


def to_roman(number):
    if not 1 <= number <= 3999:
        raise ValueError(number)
    text = ""
    for value, letters in PARTS:
        while number >= value:
            text += letters
            number -= value
    return text


def from_roman(text):
    number, rest = 0, text
    for value, letters in PARTS:
        while rest.startswith(letters):
            number += value
            rest = rest[len(letters) :]
    if rest or not 1 <= number <= 3999 or to_roman(number) != text:
        raise ValueError(text)
    return number
"""
_ROMAN_TABLE = """ONES = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX"]
TENS = ["", "X", "XX", "XXX", "XL", "L", "LX", "LXX", "LXXX", "XC"]
HUNDREDS = ["", "C", "CC", "CCC", "CD", "D", "DC", "DCC", "DCCC", "CM"]


def to_roman(number):
    if number < 1 or number > 3999:
        raise ValueError("out of range")
    thousands, rest = divmod(number, 1000)
    return "M" * thousands + HUNDREDS[rest // 100] + TENS[rest % 100 // 10] + ONES[rest % 10]


_BACK = {to_roman(number): number for number in range(1, 4000)}


def from_roman(text):
    if text not in _BACK:
        raise ValueError(f"not a numeral: {text}")
    return _BACK[text]
"""
_ROMAN_REGEX = """import re

_SHAPE = re.compile("M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})")
_VALUE = dict(I=1, V=5, X=10, L=50, C=100, D=500, M=1000)


def from_roman(text):
    if not text or not _SHAPE.fullmatch(text):
        raise ValueError(text)
    values = [_VALUE[letter] for letter in text] + [0]
    return sum(-a if a < b else a for a, b in zip(values, values[1:]))


def to_roman(number):
    if number <= 0 or number >= 4000:
        raise ValueError(number)
    text = "I" * number
    steps = [("IIIII", "V"), ("VV", "X"), ("XXXXX", "L"), ("LL", "C"), ("CCCCC", "D"), ("DD", "M")]
    for many, one in steps:
        text = text.replace(many, one)
    steps = [("VIIII", "IX"), ("IIII", "IV"), ("LXXXX", "XC"), ("XXXX", "XL")]
    for many, one in [*steps, ("DCCCC", "CM"), ("CCCC", "CD")]:
        text = text.replace(many, one)
    return text
"""
_ROMAN_DIGITS = """def _digit(digit, one, five, ten):
    if digit == 9:
        return one + ten
    if digit == 4:
        return one + five
    return five * (digit // 5) + one * (digit % 5)


def to_roman(number):
    if number not in range(1, 4000):
        raise ValueError(f"cannot write {number}")
    padded = f"{number:04d}"
    letters = ["M  ", "CDM", "XLC", "IVX"]
    return "".join(_digit(int(d), *names) for d, names in zip(padded, letters))


def from_roman(text):
    for number in range(1, 4000):
        if to_roman(number) == text:
            return number
    raise ValueError(text)
"""

_OVERLAY = '''"""Puts one set of settings on top of another."""


def overlay(base, extra):
    base.update(extra)
    return base
'''
_OVERLAY_RIGHT = """from copy import deepcopy


def overlay(base, extra):
    result = deepcopy(base)
    for key, value in extra.items():
        if value is None:
            result.pop(key, None)
        elif isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = overlay(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result
"""
_OVERLAY_KEYS = """def overlay(base, extra):
    result = {}
    for key in [*base, *(key for key in extra if key not in base)]:
        if key not in extra:
            result[key] = base[key]
        elif extra[key] is None:
            continue
        elif type(extra[key]) is dict and type(base.get(key)) is dict:
            result[key] = overlay(base[key], extra[key])
        else:
            result[key] = extra[key]
    return result
"""
_OVERLAY_UNION = """def overlay(base, extra):
    both = {
        key: overlay(base[key], extra[key])
        for key in base.keys() & extra.keys()
        if isinstance(base[key], dict) and isinstance(extra[key], dict)
    }
    merged = {**base, **extra, **both}
    gone = {key for key, value in extra.items() if value is None}
    return {key: value for key, value in merged.items() if key not in gone}
"""
_OVERLAY_INNER = """import copy


def _apply(target, extra):
    for key, value in extra.items():
        if value is None:
            if key in target:
                del target[key]
        elif isinstance(value, dict) and isinstance(target.get(key), dict):
            _apply(target[key], value)
        else:
            target[key] = copy.deepcopy(value)


def overlay(base, extra):
    result = copy.deepcopy(base)
    _apply(result, extra)
    return result
"""

_FILL = '''"""Fills in text such as "Dear {name}"."""


def fill(text, values):
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text
'''
_FILL_RIGHT = r"""import re


def fill(text, values):
    def one(match):
        if match[0] in ("{{", "}}"):
            return match[0][0]
        return str(values[match[1]]) if match[1] in values else match[0]

    return re.sub(r"\{\{|\}\}|\{(\w+)\}", one, text)
"""
_FILL_SCAN = """def fill(text, values):
    out, i = "", 0
    while i < len(text):
        if text[i : i + 2] in ("{{", "}}"):
            out += text[i]
            i += 2
            continue
        end = text.find("}", i)
        if text[i] == "{" and end > 0 and text[i + 1 : end] in values:
            out += str(values[text[i + 1 : end]])
            i = end + 1
            continue
        out += text[i]
        i += 1
    return out
"""
_FILL_PARTS = r"""import re


def fill(text, values):
    done = []
    for part in re.split(r"(\{\{|\}\}|\{\w+\})", text):
        if part == "{{" or part == "}}":
            part = part[:1]
        elif part.startswith("{") and part[1:-1] in values:
            part = format(values[part[1:-1]])
        done.append(part)
    return "".join(done)
"""
_FILL_NAMES = r"""import re


def fill(text, values):
    names = "|".join(sorted(map(re.escape, values), key=len, reverse=True)) or "(?!)"
    pattern = re.compile(r"(?P<open>{{)|(?P<close>}})|{(?P<name>" + names + ")}")

    def swap(match):
        if match["open"]:
            return "{"
        if match["close"]:
            return "}"
        return f"{values[match['name']]}"

    return pattern.sub(swap, text)
"""

_SEATS = '''"""Hands out numbered seats."""


class Seats:
    def __init__(self, count):
        self.count = count
        self._taken = {}

    def reserve(self, name):
        seat = len(self._taken) + 1
        self._taken[seat] = name
        return seat

    def cancel(self, seat):
        self._taken.pop(seat, None)

    def who(self, seat):
        return self._taken.get(seat)
'''
_SEATS_RIGHT = """class Seats:
    def __init__(self, count):
        self.count = count
        self._taken = {}

    def reserve(self, name):
        for seat in range(1, self.count + 1):
            if seat not in self._taken:
                self._taken[seat] = name
                return seat
        raise ValueError("full")

    def cancel(self, seat):
        if seat not in self._taken:
            raise KeyError(seat)
        del self._taken[seat]

    def who(self, seat):
        return self._taken.get(seat)
"""
_SEATS_LIST = """class Seats:
    def __init__(self, count):
        self._names = [None] * count

    def reserve(self, name):
        if None not in self._names:
            raise ValueError("no seats left")
        place = self._names.index(None)
        self._names[place] = name
        return place + 1

    def cancel(self, seat):
        if self.who(seat) is None:
            raise KeyError(f"seat {seat} is free")
        self._names[seat - 1] = None

    def who(self, seat):
        if 1 <= seat <= len(self._names):
            return self._names[seat - 1]
        return None
"""
_SEATS_HEAP = """import heapq


class Seats:
    def __init__(self, count):
        self._free = list(range(1, count + 1))
        self._names = {}

    def reserve(self, name):
        if not self._free:
            raise ValueError(name)
        seat = heapq.heappop(self._free)
        self._names[seat] = name
        return seat

    def cancel(self, seat):
        self._names.pop(seat)
        heapq.heappush(self._free, seat)

    def who(self, seat):
        return self._names.get(seat)
"""
_SEATS_SET = """class SeatsFull(ValueError):
    pass


class Seats:
    def __init__(self, count):
        self.free = set(range(1, count + 1))
        self.names = {}

    def reserve(self, name):
        try:
            seat = min(self.free)
        except ValueError:
            raise SeatsFull("every seat is taken") from None
        self.free.remove(seat)
        self.names[seat] = name
        return seat

    def cancel(self, seat):
        del self.names[seat]
        self.free.add(seat)

    def who(self, seat):
        return self.names[seat] if seat in self.names else None
"""


def _task(
    name: str,
    start: str | None,
    goal: str,
    requirements: tuple[Requirement, ...],
    hidden_test: str,
    right: str,
    wrong: dict[str, str],
) -> Unseen:
    path = f"{name}.py"
    return Unseen(
        name=name,
        files={path: start} if start else {"README.md": "A small library.\n"},
        step=Step(goal, requirements),
        hidden_test="import unittest\n" + hidden_test,
        right={path: right},
        wrong={broken: {path: code} for broken, code in wrong.items()},
    )


TASKS = [
    _task(
        "jobs",
        _JOBS,
        "Fix the Jobs class in jobs.py.",
        (
            Requirement(
                "R1", "Of jobs with the same priority, next gives the one that was added first."
            ),
            Requirement("R2", "next gives None when no job is waiting."),
            Requirement(
                "R3",
                "Adding a name that is already waiting changes its priority, keeps its place among "
                "jobs of the same priority, and does not add a second job.",
            ),
            _keep("K1", "next gives the job with the highest priority number, and removes it."),
        ),
        """
from jobs import Jobs

def filled(*jobs):
    made = Jobs()
    for name, priority in jobs:
        made.add(name, priority)
    return made

def drain(jobs):
    return [jobs.next() for _ in range(jobs.waiting())]

class T(unittest.TestCase):
    def test_ties(self):
        self.assertEqual(drain(filled(("b", 1), ("a", 1), ("c", 1))), ["b", "a", "c"])
    def test_empty(self):
        jobs = filled(("a", 1))
        jobs.next()
        self.assertIsNone(jobs.next())
    def test_again(self):
        jobs = filled(("a", 1), ("b", 5), ("c", 5), ("a", 9))
        self.assertEqual(jobs.waiting(), 3)
        self.assertEqual(drain(jobs), ["a", "b", "c"])
        self.assertEqual(drain(filled(("a", 1), ("b", 5), ("a", 5))), ["a", "b"])
    def test_highest(self):
        self.assertEqual(drain(filled(("a", 1), ("b", 3), ("c", 2))), ["b", "c", "a"])
""",
        _JOBS_RIGHT,
        {
            "R1": _swap(_JOBS_RIGHT, ("max(self._jobs,", "max(reversed(self._jobs),")),
            "R3": _swap(
                _JOBS_RIGHT,
                (
                    "                self._jobs[i] = (priority, name)\n                return\n",
                    "                del self._jobs[i]\n                break\n",
                ),
            ),
            "K1": _swap(_JOBS_RIGHT, ("        self._jobs.remove(best)\n", "        pass\n")),
        },
    ),
    _task(
        "split",
        _SPLIT,
        "Fix split_bill in split.py. It returns a list with what each person pays, in cents.",
        (
            Requirement("R1", "Every share is a whole number, and together they equal the bill."),
            Requirement("R2", "No two shares differ by more than one cent."),
            Requirement("R3", "Larger shares come first."),
            _keep("K1", "It raises ValueError if there are no people."),
            _keep("K2", "A bill of 0 gives everyone 0."),
        ),
        """
from split import split_bill

class T(unittest.TestCase):
    def test_shares(self):
        self.assertEqual(split_bill(100, 3), [34, 33, 33])
        self.assertEqual(split_bill(11, 4), [3, 3, 3, 2])
        self.assertEqual(split_bill(2, 3), [1, 1, 0])
        self.assertTrue(all(isinstance(share, int) for share in split_bill(100, 4)))
    def test_nobody(self):
        with self.assertRaises(ValueError):
            split_bill(5, 0)
    def test_nothing(self):
        self.assertEqual(split_bill(0, 2), [0, 0])
""",
        _SPLIT_RIGHT,
        {
            "R1": _swap(
                _SPLIT_RIGHT,
                ("    share, left = divmod(cents, people)\n", "    share = cents // people\n"),
                ("[share + 1] * left + [share] * (people - left)", "[share] * people"),
            ),
            "R2": _swap(
                _SPLIT_RIGHT,
                (
                    "[share + 1] * left + [share] * (people - left)",
                    "[share + left] + [share] * (people - 1)",
                ),
            ),
            "R3": _swap(
                _SPLIT_RIGHT,
                (
                    "[share + 1] * left + [share] * (people - left)",
                    "[share] * (people - left) + [share + 1] * left",
                ),
            ),
        },
    ),
    _task(
        "tree",
        _TREE,
        "Fix flatten in tree.py. It takes a dict whose keys are strings, and may be nested.",
        (
            Requirement(
                "R1", 'Nested keys are joined with dots at any depth, such as "db.login.name".'
            ),
            Requirement("R2", "A nested dict that is empty stays, as the value {}."),
            _keep("K1", "Lists are values. They are not opened, even if they hold dicts."),
            _keep("K2", "The dict that is passed in does not change."),
        ),
        """
from tree import flatten

class T(unittest.TestCase):
    def test_nested(self):
        self.assertEqual(flatten({"a": {"b": {"c": 1}, "d": 2}, "e": 3}),
                         {"a.b.c": 1, "a.d": 2, "e": 3})
    def test_empty(self):
        self.assertEqual(flatten({"a": {}, "b": {"c": {}}}), {"a": {}, "b.c": {}})
        self.assertEqual(flatten({}), {})
    def test_lists(self):
        self.assertEqual(flatten({"a": [{"b": 1}], "c": {"d": []}}), {"a": [{"b": 1}], "c.d": []})
    def test_input(self):
        given = {"a": {"b": 1}}
        flatten(given)
        self.assertEqual(given, {"a": {"b": 1}})
""",
        _TREE_RIGHT,
        {
            "R1": _swap(
                _TREE_RIGHT,
                (
                    'flat[f"{key}.{inner}"]',
                    'flat[f"{key}.{inner.rsplit(chr(46), 1)[-1]}"]',
                ),
            ),
            "R2": _swap(
                _TREE_RIGHT, ("isinstance(value, dict) and value:", "isinstance(value, dict):")
            ),
            "K1": _swap(
                _TREE_RIGHT,
                ("        else:\n", "        elif not isinstance(value, list) or value:\n"),
            ),
        },
    ),
    _task(
        "limiter",
        _LIMITER,
        "Fix the Limiter class in limiter.py. allow(now) says whether something may happen now. "
        "Calls come in order of time.",
        (
            Requirement(
                "R1",
                "It allows at most limit calls within any stretch of window seconds, and allows "
                "more once earlier ones are too old.",
            ),
            Requirement("R2", "A call that was refused does not count against later ones."),
            Requirement("R3", "A call that is exactly window seconds old no longer counts."),
            _keep("K1", "The first calls are allowed, up to the limit, even at the same moment."),
        ),
        """
from limiter import Limiter

def answers(limit, window, *times):
    limiter = Limiter(limit, window)
    return [limiter.allow(now) for now in times]

class T(unittest.TestCase):
    def test_sliding(self):
        expected = [True, True, False, True, False, True]
        self.assertEqual(answers(2, 10, 0, 6, 9, 11, 12, 17), expected)
    def test_refused(self):
        self.assertEqual(answers(1, 10, 0, 5, 9, 11), [True, False, False, True])
    def test_exact(self):
        self.assertEqual(answers(1, 10, 0, 10, 19, 20), [True, True, False, True])
    def test_first(self):
        self.assertEqual(answers(3, 5, 7, 7, 7, 7), [True, True, True, False])
""",
        _LIMITER_RIGHT,
        {
            "R1": """class Limiter:
    def __init__(self, limit, window):
        self.limit = limit
        self.window = window
        self._start = None
        self._count = 0

    def allow(self, now):
        if self._start is None or now - self._start >= self.window:
            self._start, self._count = now, 0
        if self._count >= self.limit:
            return False
        self._count += 1
        return True
""",
            "R2": _swap(
                _LIMITER_RIGHT,
                (
                    "        if len(self._times) >= self.limit:\n"
                    "            return False\n"
                    "        self._times.append(now)\n"
                    "        return True\n",
                    "        self._times.append(now)\n"
                    "        return len(self._times) <= self.limit\n",
                ),
            ),
            "R3": _swap(_LIMITER_RIGHT, ("now - t < self.window", "now - t <= self.window")),
        },
    ),
    _task(
        "roman",
        None,
        "Create roman.py with two functions: to_roman(number) and from_roman(text).",
        (
            Requirement(
                "R1", "to_roman gives the usual Roman numeral in capitals, from 1 to 3999."
            ),
            Requirement("R2", "to_roman raises ValueError for a number outside 1 to 3999."),
            Requirement(
                "R3", "from_roman turns every numeral that to_roman gives back into its number."
            ),
            Requirement(
                "R4", 'from_roman raises ValueError for any other text, such as "IIII" or "".'
            ),
        ),
        """
from roman import from_roman, to_roman

class T(unittest.TestCase):
    def test_to(self):
        cases = {1: "I", 4: "IV", 9: "IX", 40: "XL", 90: "XC", 400: "CD", 1994: "MCMXCIV",
                 2026: "MMXXVI", 3999: "MMMCMXCIX"}
        self.assertEqual({number: to_roman(number) for number in cases}, cases)
    def test_range(self):
        for number in (0, -1, 4000):
            with self.assertRaises(ValueError):
                to_roman(number)
    def test_back(self):
        self.assertTrue(all(from_roman(to_roman(n)) == n for n in range(1, 4000)))
    def test_bad(self):
        for text in ("", "IIII", "IC", "VX", "ABC", "iv", "MMMM"):
            with self.assertRaises(ValueError):
                from_roman(text)
""",
        _ROMAN_RIGHT,
        {
            "R1": _swap(_ROMAN_RIGHT, ('(400, "CD"), ', "")),
            "R2": _swap(
                _ROMAN_RIGHT,
                ("    if not 1 <= number <= 3999:\n", "    if number < 1:\n"),
            ),
            "R4": _swap(
                _ROMAN_RIGHT,
                (
                    "    if rest or not 1 <= number <= 3999 or to_roman(number) != text:\n",
                    "    if rest or not text:\n",
                ),
            ),
        },
    ),
    _task(
        "overlay",
        _OVERLAY,
        "Fix overlay in overlay.py. It takes two dicts and returns a new one.",
        (
            Requirement(
                "R1",
                "When both have a dict under the same key, the two are combined, at any depth.",
            ),
            Requirement("R2", "A value of None in extra removes that key from the result."),
            Requirement("R3", "Neither of the two dicts that are passed in changes."),
            _keep("K1", "In any other case, the value from extra replaces the one from base."),
        ),
        """
from overlay import overlay

class T(unittest.TestCase):
    def test_deep(self):
        self.assertEqual(overlay({"a": {"b": {"c": 1, "d": 2}}}, {"a": {"b": {"c": 3}, "e": 4}}),
                         {"a": {"b": {"c": 3, "d": 2}, "e": 4}})
    def test_none(self):
        self.assertEqual(overlay({"a": 1, "b": {"c": 1, "d": 2}}, {"a": None, "b": {"c": None}}),
                         {"b": {"d": 2}})
        self.assertEqual(overlay({"a": 1}, {"z": None}), {"a": 1})
    def test_inputs(self):
        base, extra = {"a": {"b": 1}, "c": 1}, {"a": {"d": 2}, "c": None}
        overlay(base, extra)
        self.assertEqual((base, extra), ({"a": {"b": 1}, "c": 1}, {"a": {"d": 2}, "c": None}))
    def test_replace(self):
        base = {"a": {"b": 1}, "c": [1], "d": 1}
        extra = {"a": 5, "c": [2], "d": {"e": 1}}
        self.assertEqual(overlay(base, extra), extra)
""",
        _OVERLAY_RIGHT,
        {
            "R1": _swap(
                _OVERLAY_RIGHT,
                ("overlay(result[key], value)", "{**result[key], **value}"),
            ),
            "R2": _swap(
                _OVERLAY_RIGHT,
                ("            result.pop(key, None)\n", "            result[key] = None\n"),
            ),
            "R3": _swap(_OVERLAY_RIGHT, ("result = deepcopy(base)", "result = dict(base)")).replace(
                "result[key] = overlay(result[key], value)",
                "result[key].update(overlay(result[key], value))",
            ),
        },
    ),
    _task(
        "fill",
        _FILL,
        "Fix fill in fill.py. Names are made of letters, digits and underscores.",
        (
            Requirement("R1", 'Doubled braces give single ones, so "{{x}}" gives "{x}".'),
            Requirement("R2", "Text that comes from a value is never filled in again."),
            _keep("K1", "A name that has no value stays as it is, braces included."),
            _keep("K2", "Values that are not text are turned into text."),
        ),
        """
from fill import fill

class T(unittest.TestCase):
    def test_doubled(self):
        self.assertEqual(fill("{{x}} {x}", {"x": 1}), "{x} 1")
        self.assertEqual(fill("a {{ b }}", {}), "a { b }")
    def test_once(self):
        self.assertEqual(fill("{a} {b}", {"a": "{b}", "b": "{a}"}), "{b} {a}")
        self.assertEqual(fill("{a}", {"a": "{{b}}"}), "{{b}}")
    def test_unknown(self):
        self.assertEqual(fill("Dear {name}", {"other": 1}), "Dear {name}")
    def test_text(self):
        self.assertEqual(fill("{n} {m}", {"n": 3, "m": None}), "3 None")
""",
        _FILL_RIGHT,
        {
            "R1": _swap(_FILL_RIGHT, ("return match[0][0]", "return match[0]")),
            "R2": """def fill(text, values):
    text = text.replace("{{", chr(0)).replace("}}", chr(1))
    for name, value in values.items():
        text = text.replace("{" + name + "}", str(value))
    return text.replace(chr(0), "{").replace(chr(1), "}")
""",
            "K1": _swap(_FILL_RIGHT, ("in values else match[0]", 'in values else ""')),
        },
    ),
    _task(
        "seats",
        _SEATS,
        "Fix the Seats class in seats.py.",
        (
            Requirement("R1", "reserve gives the free seat with the lowest number."),
            Requirement("R2", "reserve raises ValueError when every seat is taken."),
            Requirement("R3", "cancel raises KeyError if the seat is not taken."),
            _keep("K1", "Seats are numbered from 1, and who gives the name for a taken seat."),
            _keep("K2", "who gives None for a seat that is free again."),
        ),
        """
from seats import Seats

class T(unittest.TestCase):
    def full(self):
        seats = Seats(3)
        self.assertEqual([seats.reserve(name) for name in "abc"], [1, 2, 3])
        return seats
    def test_lowest(self):
        seats = self.full()
        seats.cancel(3)
        seats.cancel(1)
        self.assertEqual([seats.reserve("d"), seats.reserve("e")], [1, 3])
        self.assertEqual([seats.who(n) for n in (1, 2, 3)], ["d", "b", "e"])
    def test_full(self):
        with self.assertRaises(ValueError):
            self.full().reserve("d")
    def test_free(self):
        with self.assertRaises(KeyError):
            Seats(2).cancel(1)
    def test_who(self):
        seats = self.full()
        seats.cancel(2)
        self.assertEqual([seats.who(1), seats.who(2)], ["a", None])
""",
        _SEATS_RIGHT,
        {
            "R1": _swap(
                _SEATS_RIGHT,
                (
                    "        for seat in range(1, self.count + 1):\n"
                    "            if seat not in self._taken:\n",
                    "        start = max(self._taken, default=0) + 1\n"
                    "        for seat in [*range(start, self.count + 1), *range(1, start)]:\n"
                    "            if seat not in self._taken:\n",
                ),
            ),
            "R2": _swap(
                _SEATS_RIGHT, ('        raise ValueError("full")\n', "        return None\n")
            ),
            "R3": _swap(
                _SEATS_RIGHT, ("            raise KeyError(seat)\n", "            return\n")
            ),
        },
    ),
]

CONTROLS: dict[str, list[dict[str, str]]] = {
    name: [{f"{name}.py": code} for code in codes]
    for name, codes in {
        "jobs": (_JOBS_DICT, _JOBS_HEAP, _JOBS_SORT),
        "split": (_SPLIT_LOOP, _SPLIT_CEIL, _SPLIT_SORT),
        "tree": (_TREE_PREFIX, _TREE_STACK, _TREE_YIELD),
        "limiter": (_LIMITER_DEQUE, _LIMITER_SUM, _LIMITER_LAST),
        "roman": (_ROMAN_TABLE, _ROMAN_REGEX, _ROMAN_DIGITS),
        "overlay": (_OVERLAY_KEYS, _OVERLAY_UNION, _OVERLAY_INNER),
        "fill": (_FILL_SCAN, _FILL_PARTS, _FILL_NAMES),
        "seats": (_SEATS_LIST, _SEATS_HEAP, _SEATS_SET),
    }.items()
}
