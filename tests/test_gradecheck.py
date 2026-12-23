"""The draw for the check of the grades: anybody can repeat it, and nobody can steer it."""

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import gradecheck as g

PIECES = [
    (
        g.fingerprint(f"b2-{task:02}", {"a.py": f"x = {n}\n"}),
        f"b2-{task:02}",
        "right" if n else "wrong",
    )
    for task in range(30)
    for n in range(4)
]


def test_the_list_and_the_draw_do_not_depend_on_the_order_that_we_give() -> None:
    text = g.sheet("word", PIECES)
    assert text == g.sheet("word", PIECES[::-1]) and text.startswith("word\n")
    drawn = g.draw(text, "ab" * 32, 20)
    # As the plan says it, done by hand.
    by_hand: list[str] = []
    tasks: set[str] = set()
    for piece, task, _ in sorted(
        PIECES, key=lambda one: hashlib.sha256((("ab" * 32) + ":" + one[0]).encode()).hexdigest()
    ):
        if task not in tasks:
            tasks.add(task)
            by_hand.append(piece)
    assert drawn == by_hand[:20]
    assert drawn != g.draw(text, "cd" * 32, 20)


def test_at_most_one_from_a_task_and_later_none_from_the_tasks_before() -> None:
    text = g.sheet("word", PIECES)
    task_of = {piece: task for piece, task, _ in PIECES}
    first = {task_of[one] for one in g.draw(text, "ab" * 32, 20)}
    assert len(first) == 20
    more = {task_of[one] for one in g.draw(text, "cd" * 32, 10, first)}
    assert len(more) == 10 and not more & first
    with pytest.raises(ValueError, match="too few"):
        g.draw(text, "cd" * 32, 11, first)
    with pytest.raises(ValueError, match="twice"):
        g.sheet("word", [*PIECES, PIECES[0]])


def test_a_round_is_named_by_its_time() -> None:
    assert g.comes_out(1) == g.BEGAN and g.round_at(g.BEGAN) == 1
    number = g.round_at(1_800_000_000)
    assert g.comes_out(number - 1) < 1_800_000_000 <= g.comes_out(number)


def test_the_value_needs_two_servers_that_agree() -> None:
    signature = "ab" * 48
    value = hashlib.sha256(bytes.fromhex(signature)).hexdigest()
    row = {"round": 7, "signature": signature, "randomness": value}
    assert g.agreed(7, [row, row]) == value
    other = row | {"signature": "cd" * 48}
    for rows in (
        [],
        [row],
        [row, other],
        [row, row | {"round": 8}],
        [row, row | {"randomness": "0"}],
    ):
        with pytest.raises(SystemExit):
            g.agreed(7, rows)
