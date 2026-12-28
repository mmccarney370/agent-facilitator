"""Tests all open practice pieces, both those that we call right and those that we call wrong.

    python check_controls.py > controls-checked.txt

The controls for the readers come from these pieces. `control_probes.py` holds the inputs and the right results, written
from the briefs alone, and runs in the container without a network. No sealed task is involved, and no model.
"""

# ruff: noqa: E501
from __future__ import annotations

import json
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import reading

HERE = Path(__file__).resolve().parent
IMAGE = "agent-facilitator-sandbox:dev"
Row = dict[str, Any]


def every_piece() -> dict[str, Row]:
    """The 128 that controls are drawn from, and our 48 other answers that count in the published result."""
    found = {
        name: {key: row[key] for key in ("task", "correct", "files")}
        for name, row in reading.practice().items()
    }
    from sixteen_tasks import CONTROLS

    for task, answers in CONTROLS.items():
        for number, files in enumerate(answers):
            found[f"{task}-control{number}"] = {"task": task, "correct": True, "files": files}
    return found


def tried(row: Row) -> Row:
    done = subprocess.run(
        ["docker", "run", "--rm", "-i", "--network", "none", "--read-only", "--memory", "1g",
         "-v", f"{HERE / 'control_probes.py'}:/probe.py:ro", "--entrypoint", "python3", IMAGE, "/probe.py"],
        input=json.dumps(row), text=True, capture_output=True, timeout=300,
    )  # fmt: skip
    if done.returncode:  # It cannot even be loaded.
        return {"cases": {}, "fails": {"plain": [1, done.stderr.strip().splitlines()[-1][:200]]}}
    result: Row = json.loads(done.stdout)
    return result


def main() -> None:
    pieces = every_piece()
    with ThreadPoolExecutor(4) as pool:
        found = dict(zip(pieces, pool.map(tried, pieces.values()), strict=True))
    for right in (True, False):
        some = {
            name: found[name]["fails"] for name, row in pieces.items() if row["correct"] == right
        }
        cases = sum(sum(found[name]["cases"].values()) for name in some)
        print(
            f"{len(some)} pieces that we call {'right' if right else 'wrong'}, {cases} cases in all."
        )
        if right:
            print("Those with any case that ends otherwise:")
            some = {name: fails for name, fails in some.items() if set(fails) - {"silent"}}
        else:
            none = [name for name, fails in some.items() if not fails]
            print(
                f"Without any fault that shows: {none or 'none'}. Those without one on an ordinary input:"
            )
            some = {
                name: fails
                for name, fails in some.items()
                if not any(kind.startswith("plain") for kind in fails)
            }
        for name, fails in sorted(some.items()):
            for kind, (many, first) in fails.items():
                print(f"- {name}, {kind}, {many} cases: {first}")
        print()


if __name__ == "__main__":
    main()
