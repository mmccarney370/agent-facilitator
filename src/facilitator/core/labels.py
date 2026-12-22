"""Asks the owner whether each stop was right, before showing what the verifier said.

    python -m facilitator.core.labels FILE

The file holds one JSON record per stop and belongs with the project's private data. Never put it in
a public repository.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from facilitator.core.trust import Labelled, Source, standing
from facilitator.verify.verdict import State


class Record(BaseModel):
    id: str
    verifier: str  # Changing the verifier starts the count again.
    goal: str
    requirements: list[str]
    files: dict[str, int]  # Changed lines in each file.
    diff: str  # Where to read the full change.
    verdict: State
    reasons: list[str]
    label: Literal["right", "wrong", "unsure"] | None = None
    source: Source | None = None


def settle(old_tests_pass: bool, held_back_pass: bool | None) -> tuple[bool, Source] | None:
    """Label a clear case. None means that the owner has to look.

    Passing the project's older tests settles nothing, because they do not cover the new step. Tests
    that the session wrote are never used here.
    """
    if not old_tests_pass:
        return False, "suite"
    if held_back_pass is not None:
        return held_back_pass, "held_back"
    return None


def load(path: Path) -> list[Record]:
    if not path.exists():
        return []
    return [Record.model_validate_json(line) for line in path.read_text().splitlines()]


def save(path: Path, records: list[Record]) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text("".join(record.model_dump_json() + "\n" for record in records))
    temporary.replace(path)


def summary(record: Record) -> str:
    """What the owner sees. It must not hint at the verdict."""
    files = [f"  {name} ({lines} lines)" for name, lines in record.files.items()]
    needs = [f"  - {text}" for text in record.requirements]
    lines = [f"Stop {record.id}: {record.goal}", "It must:", *needs, "It changed:", *files]
    lines += [f"Full change: {record.diff}", "The project's older tests pass."]
    return "\n".join(lines)


def _judge(record: Record, ask: Callable[[str], str]) -> Literal["right", "wrong", "unsure"] | None:
    """Go through the requirements one at a time. None means that the owner stopped.

    A wrong stop that the verifier called done counts only if the owner notices it, so those stops
    need the most care. Saying which they are would give the verdict away, so every stop gets it.
    """
    answers = []
    for number, text in enumerate(record.requirements, 1):
        answer = ""
        while answer not in ("y", "n", "u", "q"):
            question = f"  {number}. {text}\n     Met? [y]es, [n]o, [u]nsure, [q]uit: "
            answer = ask(question).strip().lower()
        if answer == "q":
            return None
        answers.append(answer)
    return "wrong" if "n" in answers else "unsure" if "u" in answers else "right"


def ask_owner(
    path: Path,
    ask: Callable[[str], str],
    show: Callable[[str], None],
    *,
    confirmed: bool = False,
) -> None:
    """`confirmed` says whether the verifier has passed the sealed set. None has so far."""
    records = load(path)
    waiting = [record for record in records if record.label is None]
    show(f"{len(waiting)} stops need your judgement.")
    for record in waiting:
        show("\n" + summary(record))
        label = _judge(record, ask)
        if label is None:
            break
        record.label = label
        record.source = "owner"
        save(path, records)  # Before the verdict is shown, so an answer cannot be changed after it.
        show(f"The verifier said: {record.verdict}. {' '.join(record.reasons)}")
    if records:
        show("\n" + str(standing(labelled(records, records[-1].verifier), confirmed=confirmed)))


def labelled(records: list[Record], verifier: str) -> list[Labelled]:
    return [
        Labelled(record.verdict, record.label == "right", record.source)
        for record in records
        if record.verifier == verifier and record.source and record.label in ("right", "wrong")
    ]


if __name__ == "__main__":
    ask_owner(Path(sys.argv[1]), input, print)
