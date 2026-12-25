"""The counts before the grading, on made-up tries. No task is read."""

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

HERE = Path(__file__).parent.parent / "experiments/2026-12-22-sealed-set"
spec = importlib.util.spec_from_file_location("sealed_counts", HERE / "counts.py")
assert spec is not None and spec.loader is not None
counts: Any = importlib.util.module_from_spec(spec)
sys.modules["sealed_counts"] = counts
spec.loader.exec_module(counts)


def row(who: str, **more: Any) -> dict[str, Any]:
    good = {"agent": who, "task": "t", "brief": "b", "files": {}, "changed": True, "errors": []}
    return good | {"cut off": False, "ended": "finished", "server at fault": ""} | more


def put(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


@pytest.fixture
def tries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Two tries for each agent. Gemma's second one ran twice, and the first was thrown out."""
    monkeypatch.setattr(counts, "PLANNED", 2)
    for who in counts.WHO:
        for number in (1, 2):
            put(tmp_path / f"b14/work/{who}-t-{number}.json", row(who, seconds=10))
    limit = {"cut off": True, "ended": "cancelled", "changed": False, "seconds": 300}
    lost = row("gemma", **limit) | {"errors": [counts.LOST], "server at fault": "not reached"}
    put(tmp_path / "b14/thrown-out/gemma-t-2.1.json", {"name": "gemma-t-2", "why": "server"} | lost)
    stuck = row("gemma", **limit) | {"errors": ["/v1/messages 500 x"] * 3}
    put(tmp_path / "b9/thrown-out/gemma-t-1.1.json", {"name": "gemma-t-1", "why": "server"} | stuck)
    put(tmp_path / "b6/thrown-out/gemma-t-1.1.json", {"name": "gemma-t-1", "why": "interrupted"})
    return tmp_path


def line(folder: Path, start: str) -> list[int]:
    (found,) = [one for one in counts.told(folder) if one.strip().startswith(start)]
    return [int(n) for n in found.split()[-3:]]


def test_the_first_try_counts_and_nothing_is_lost(tries: Path) -> None:
    second = json.loads((tries / "b14/work/gemma-t-2.json").read_text())
    thrown = json.loads((tries / "b14/thrown-out/gemma-t-2.1.json").read_text())
    assert line(tries, "cut off") == [0, 0, 0] and line(tries, "thrown out") == [0, 3, 3]
    counts.settle(tries)
    now = json.loads((tries / "b14/work/gemma-t-2.json").read_text())
    assert now == {key: value for key, value in thrown.items() if key not in ("name", "why")}
    assert json.loads((tries / "b14/not-counted/gemma-t-2.json").read_text()) == second
    aside = tries / "b14/not-counted/the-first-as-it-was-thrown-out.json"
    assert json.loads(aside.read_text()) == thrown
    assert line(tries, "done, and counted") == [2, 2, 4]
    assert line(tries, "cut off") == [0, 1, 1] and line(tries, "thrown out") == [0, 2, 2]
    assert line(tries, "second tries") == [0, 1, 1]
    with pytest.raises(SystemExit):
        counts.settle(tries)
    assert json.loads((tries / "b14/work/gemma-t-2.json").read_text()) == now


def test_it_waits_for_the_last_try_and_never_acts_after_a_grade(tries: Path) -> None:
    put(tries / "b15/running.json", {"name": "qwen-t-1"})
    with pytest.raises(SystemExit, match="not ended"):
        counts.settle(tries)
    (tries / "b15/running.json").unlink()
    put(tries / "b14/work/qwen-t-1.json", row("qwen", label="right"))
    with pytest.raises(SystemExit, match="graded"):
        counts.settle(tries)
    (tries / "b14/work/qwen-t-1.json").unlink()
    with pytest.raises(SystemExit, match="not ended"):
        counts.settle(tries)
    assert (tries / "b14/thrown-out/gemma-t-2.1.json").exists()


def test_the_reasons_name_no_task(tries: Path) -> None:
    text = "\n".join(counts.told(tries))
    assert "BY MISTAKE" in text and "the owner's own work" in text and "stuck" in text
    assert "-t-" not in text


def test_a_changed_file_of_the_verifier_is_named(tmp_path: Path) -> None:
    assert counts.changed(HERE.parent.parent) == []
    assert len(counts.changed(tmp_path)) == 18
