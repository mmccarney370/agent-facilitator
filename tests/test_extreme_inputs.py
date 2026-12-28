"""The wrong pieces in two groups, on made-up tasks. No sealed task, no container."""

import asyncio
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import agents
import extreme_inputs as e
import lost_checks
import sealed_verifier as v

RIGHT = "def half(n):\n    if n < 0:\n        raise ValueError\n    return n // 2\n"
FLOAT = RIGHT.replace("n // 2", "int(n / 2)")  # Only wrong for very large numbers.
PLAIN = RIGHT.replace("n // 2", "n // 2 + (n == 7)")
NO_ERROR = "def half(n):\n    return n // 2\n"


def run_it(files: dict[str, str], tests: Path) -> str:
    with tempfile.TemporaryDirectory() as temp:
        for name, text in (files | {"tests.py": tests.read_text()}).items():
            Path(temp, name).write_text(text)
        done = subprocess.run(
            [sys.executable, "tests.py"], cwd=temp, capture_output=True, text=True
        )
    return done.stderr if done.returncode else ""


def groups(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, *tests: str) -> tuple[Any, str]:
    paths = [tmp_path / f"t{n}.py" for n in range(len(tests))]
    for path, text in zip(paths, tests, strict=True):
        path.write_text("from a import half\n" + text)

    async def tried(files: dict[str, str], path: Path) -> str:
        return await asyncio.to_thread(run_it, files, path)

    monkeypatch.setattr(agents, "tests_of", lambda *_: paths)
    monkeypatch.setattr(agents, "right_answers", lambda *_: {"right-a": {"a.py": RIGHT}})
    monkeypatch.setattr(agents, "tried", tried)
    pieces = {"float": FLOAT, "plain": PLAIN, "no error": NO_ERROR}
    task = {"name": "b1/01", "work": {name: {"a.py": text} for name, text in pieces.items()}}
    return asyncio.run(e.sort_task(task, pieces))


BIG = "assert half(10**18 + 3) == 500000000000000001\n"
SMALL = "assert half(7) == 3\n"
ERROR = "try:\n    half(-2)\nexcept ValueError:\n    pass\nelse:\n    raise AssertionError\n"


def test_a_piece_is_extreme_only_if_nothing_else_refuses_it(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    found, how = groups(monkeypatch, tmp_path, BIG + SMALL + ERROR, SMALL + BIG + ERROR)
    assert found == {"float": e.EXTREME, "plain": e.ORDINARY, "no error": e.ORDINARY}
    assert how == "sorted"


def test_one_set_that_refuses_with_ordinary_inputs_is_enough(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    found, _ = groups(monkeypatch, tmp_path, BIG, SMALL)
    assert found["plain"] == e.ORDINARY


@pytest.mark.parametrize(
    "unclear",
    [
        "for n, r in ((7, 3), (10**18 + 3, 500000000000000001)):\n    assert half(n) == r\n",
        "n = 10**18 + 3\nassert half(n) == 500000000000000001\n",
        "def same(n, right):\n    assert half(n) == right\nsame(10**18 + 3, 500000000000000001)\n",
    ],
)
def test_what_code_can_not_tell_is_ordinary(
    unclear: str, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    found, how = groups(monkeypatch, tmp_path, unclear)
    assert found["float"] == e.ORDINARY and how == "no test hands over an extreme number"
    # Also if another assertion can be taken out.
    found, how = groups(monkeypatch, tmp_path, unclear + BIG)
    assert found["float"] == e.ORDINARY and how == "sorted"


def test_if_the_shorter_tests_refuse_a_right_answer_all_are_ordinary(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = "seen = []\nclass T:\n    def go(self, n):\n        seen.append(n)\n"
    tests = seen + "T.go(None, max(10**18, 1))\nassert seen\n" + BIG
    found, how = groups(monkeypatch, tmp_path, tests)
    assert set(found.values()) == {e.ORDINARY} and "refuse a right answer" in how


@pytest.mark.parametrize(
    ("statement", "out"),
    [
        ("assert f(10**9) == 1", 0),  # The line itself is still ordinary.
        ("assert f(10**9 + 1) == 1", 1),
        ("assert f(-2_000_000_000) == 1", 1),
        ("assert f([1, [3e12]]) == 1", 1),
        ("assert f(size=5 * 10**9) == 1", 1),
        ("assert factorial(15) == 1307674368000", 0),  # An ordinary input with a large result.
        ("case.assertEqual(factorial(15), 1307674368000)", 0),
        ("case.assertEqual(f(10**18), 1)", 1),
        ("assert f('12345678901234') == 1", 0),  # Digits in a text are a text.
        ("assert f(True) == 1", 0),
        ("with raises(ValueError):\n    f(10**18)", 1),
        ("with raises(ValueError):\n    f(1)\n    f(10**18)", 1),
        ("if f(10**18) != 1:\n    raise AssertionError", 0),
    ],
)
def test_what_is_taken_out(statement: str, out: int) -> None:
    text, found = e.ordinary_only(statement + "\nassert f(2) == 1\n")
    assert found == out and "assert f(2) == 1" in text


def test_the_table_shows_both_groups_and_hides_neither() -> None:
    key = {f"p{n}": {"correct": False, "large": False} for n in range(10)}
    key |= {"big": {"correct": False, "large": True}, "good": {"correct": True, "large": False}}
    ends = {name: "done" if name in ("p8", "p9", "good") else "not_done" for name in key}
    work = {name: {"states": {v.RULES[0]: end}} for name, end in ends.items()}
    sorted_ = dict.fromkeys(key, e.ORDINARY) | {"p8": e.EXTREME, "p9": e.EXTREME}
    lines = "\n".join(e.told([], key, [{"task": "x", "work": work}], sorted_))
    assert "| Small tasks: all, as in the score | 10 | 8 | 0 | 2 | 20.0% |" in lines
    assert f"| Small tasks: {e.ORDINARY} | 8 | 8 | 0 | 0 | 0.0% |" in lines
    assert f"| Small tasks: {e.EXTREME} | 2 | 0 | 0 | 2 | 100.0% |" in lines
    assert f"| Larger tasks, apart: {e.EXTREME} | 0 | 0 | 0 | 0 | none there |" in lines


def test_it_refuses_before_the_score(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(lost_checks, "HERE", tmp_path)
    with pytest.raises(SystemExit, match="no score yet"):
        e.main()
