"""The tasks: starting files, the brief the agent gets, and tests it never sees."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    name: str
    files: dict[str, str]
    brief: str
    hidden_test: str


TASKS = [
    Task(
        name="slugify",
        files={"README.md": "A small text library.\n"},
        brief="""Create textlib.py with a function slugify(text: str, max_length: int = 40) -> str.
1. Lowercase the text.
2. Replace every run of characters other than a-z and 0-9 with one hyphen.
3. The result never starts or ends with a hyphen.
4. The result is at most max_length characters, cut off if needed. Rule 3 still holds.
5. If nothing is left, return "untitled".""",
        hidden_test="""
import unittest
from textlib import slugify

class T(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(slugify("Hello, World!"), "hello-world")
    def test_runs_and_ends(self):
        self.assertEqual(slugify("  --A   b__c--  "), "a-b-c")
    def test_non_ascii(self):
        self.assertEqual(slugify("Caf\\u00e9 9"), "caf-9")
    def test_cut(self):
        self.assertEqual(slugify("abc def", 5), "abc-d")
    def test_cut_on_hyphen(self):
        self.assertEqual(slugify("abc def", 4), "abc")
    def test_default_length(self):
        self.assertEqual(slugify("a" * 50), "a" * 40)
    def test_empty(self):
        self.assertEqual([slugify(""), slugify("!!!")], ["untitled", "untitled"])
""",
    ),
    Task(
        name="paginate",
        files={
            "paging.py": '''"""Split a list into numbered pages, starting at page 1."""


def page_count(items, size):
    return len(items) // size + 1


def get_page(items, page, size):
    if page < 1 or page > page_count(items, size):
        raise IndexError(f"no page {page}")
    start = (page - 1) * size
    return items[start : start + size]
'''
        },
        brief="""Users report an extra, empty last page in paging.py whenever the number of items is
an exact multiple of the page size. Fix it. An empty list must still have exactly one page, which
is empty. Do not change the function signatures.""",
        hidden_test="""
import unittest
from paging import get_page, page_count

class T(unittest.TestCase):
    def test_exact(self):
        self.assertEqual(page_count(list(range(10)), 5), 2)
        with self.assertRaises(IndexError):
            get_page(list(range(10)), 3, 5)
    def test_partial(self):
        self.assertEqual(page_count(list(range(11)), 5), 3)
        self.assertEqual(get_page(list(range(11)), 3, 5), [10])
    def test_empty(self):
        self.assertEqual((page_count([], 5), get_page([], 1, 5)), (1, []))
    def test_bounds(self):
        with self.assertRaises(IndexError):
            get_page([1], 0, 5)
""",
    ),
    Task(
        name="config",
        files={
            "config.py": '''"""Reads settings from KEY=VALUE text."""


def parse(text):
    settings = {}
    for line in text.splitlines():
        key, value = line.split("=")
        settings[key] = value
    return settings
''',
            "server.py": """from config import parse


def address(text):
    settings = parse(text)
    return settings["host"] + ":" + settings["port"]
""",
        },
        brief="""Improve config.py and server.py:
1. parse ignores blank lines and lines whose first non-space character is #.
2. parse strips spaces around keys and values, and a value may itself contain "=".
3. parse raises ValueError, with the 1-based line number in its message, for any other line
   without "=".
4. address uses port 8080 when port is missing. It still raises KeyError when host is missing.""",
        hidden_test="""
import unittest
from config import parse
from server import address

class T(unittest.TestCase):
    def test_comments_and_spaces(self):
        self.assertEqual(parse("# c\\n\\n  # d\\n a = 1 \\nb=2"), {"a": "1", "b": "2"})
    def test_equals_in_value(self):
        self.assertEqual(parse("url=x?a=b"), {"url": "x?a=b"})
    def test_error_has_line_number(self):
        with self.assertRaisesRegex(ValueError, "3"):
            parse("a=1\\n\\noops")
    def test_address(self):
        self.assertEqual(address("host=h\\nport=9"), "h:9")
        self.assertEqual(address("host=h"), "h:8080")
    def test_missing_host(self):
        with self.assertRaises(KeyError):
            address("port=9")
""",
    ),
]
