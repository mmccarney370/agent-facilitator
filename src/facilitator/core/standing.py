"""Where each step of a plan stands: what is built, and what has to be looked at again.

It all rests on the commits. Each names its step, by the name that the step keeps for good, and the
result of its checks, which names the exact text that the step had. So work on an older version of a
step is never taken for the present one, and a step that only moved is still the same step.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from facilitator.core.message import read
from facilitator.core.record import Commit, Result, Row, in_place
from facilitator.verify.step import Step, digest


@dataclass(frozen=True)
class Look:
    """The verifier looked once more at a step that was built before."""

    step: str
    text: str  # The digest of the version.
    commit: str  # The files that it looked at.


@dataclass(frozen=True)
class Standing:
    built: Mapping[str, Row]  # The last work on each step whose present version is in the files.
    older: Mapping[str, Row]  # Steps of which only another version is in the files.
    # Built steps that have to be checked again, each with the steps before it that are new, or
    # changed, or were built again since anybody looked.
    again: Mapping[str, tuple[str, ...]]
    committed: frozenset[str]  # Every step that was ever built, in whatever version.


def rows_of(commits: Sequence[tuple[str, str, str]], results: Mapping[str, Result]) -> list[Row]:
    """The commits that hold work, each with what was checked before it was made."""
    found = []
    for at, (name, tree, message) in enumerate(commits):
        lines = read(message)
        if not lines.step:
            continue
        result = results.get(lines.result)
        if result is None:
            raise ValueError(
                f"commit {name[:10]} for {lines.step} names a check result that is not there, so "
                "nobody can tell which version of the step was built"
            )
        found.append(Row(at, Commit(name, tree, message), result))
    return found


def stands(plan: Mapping[str, Step], rows: Sequence[Row], looks: Iterable[Look] = ()) -> Standing:
    code = in_place(rows, {*plan, *(row.result.step for row in rows)})
    place = {row.commit.name: row.at for row in rows}
    built, older = dict[str, Row](), dict[str, Row]()
    for id, step in plan.items():
        if code[id] and code[id][-1].result.kind == "work":
            last = code[id][-1]
            (built if last.result.text == digest(step.text()) else older)[id] = last
    seen = {id: row.at for id, row in built.items()}
    for one in looks:
        if one.step in built and one.text == built[one.step].result.text:
            seen[one.step] = max(seen[one.step], place.get(one.commit, 0))
    again, ids = dict[str, tuple[str, ...]](), list(plan)
    for number, id in enumerate(ids):
        since = tuple(
            one for one in ids[:number] if one not in built or built[one].at > seen.get(id, 0)
        )
        if id in built and since:
            again[id] = since
    return Standing(built, older, again, frozenset(row.result.step for row in rows))


def look_of(state: Mapping[str, Any]) -> Look | None:
    """The look that an entry of the history is about, if it is about one."""
    return Look(state["id"], state["text"], state["commit"]) if "again" in state else None
