"""The score without the endless loops, on made-up results."""

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.append(str(Path(__file__).parents[1] / "experiments" / "2026-12-22-sealed-set"))

import lost_checks
import sealed_verifier as v
import without_loops as w


def made_up(loops: int, *, done: int, large: int = 0) -> tuple[Any, Any, Any]:
    """100 tasks with two wrong pieces each. `loops` tasks have an endless one, always caught."""
    tasks, key, results = [], {}, []
    for n in range(100 + large):
        ends = ["not_done", "done" if n < done else "not_done"]
        for piece in range(2):
            key[f"{n}-{piece}"] = {
                "large": n >= 100, "correct": False, "endless": piece == 0 and n < loops,
            }  # fmt: skip
        key[f"{n}-right"] = {"large": n >= 100, "correct": True, "endless": False}
        work = {f"{n}-{piece}": {"states": {v.RULES[0]: end}} for piece, end in enumerate(ends)}
        work[f"{n}-right"] = {"states": {v.RULES[0]: "done"}}
        tasks.append({"name": str(n)})
        results.append({"task": str(n), "work": work})
    return tasks, key, results


def test_only_the_endless_pieces_of_the_small_tasks_are_left_out() -> None:
    _, _, whole, less = w.told(*made_up(30, done=4, large=5))
    assert "| 200 | 196 | 0 | 4 |" in whole and "| 170 | 166 | 0 | 4 |" in less


def test_it_says_so_when_the_score_rests_on_the_loops() -> None:
    # 4 of 200 are surely under 1 in 20, and 4 of 100 are not.
    _, _, whole, less = w.told(*made_up(100, done=4))
    assert "| yes |" in whole and "| NO |" in less


def test_both_are_the_same_sums_as_in_the_score(capsys: pytest.CaptureFixture[str]) -> None:
    tasks, key, results = made_up(0, done=3)
    pieces = [
        item | {"source": "qwen", "past the examples": False, "task": row["task"], "id": name}
        | key[name]
        for row in results for name, item in row["work"].items()
    ]  # fmt: skip
    v.claim(pieces)
    said = capsys.readouterr().out
    _, _, whole, less = w.told(tasks, key, results)
    stake = whole.split("|")[-2].strip()
    assert f"the stake grew to {stake} and" in said
    assert whole.split("|")[2:] == less.split("|")[2:]


def test_it_refuses_before_the_score(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(lost_checks, "HERE", tmp_path)
    with pytest.raises(SystemExit, match="no score yet"):
        w.main()
