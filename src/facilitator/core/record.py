"""The project's record, and the check that it is still true.

The record says where the project stands: what the owner approved, which steps are done, and which
commit and check results show it. Every field can be worked out again from sources that are kept
apart from it:

- the charter and the plan, as files;
- the owner's decisions, each naming the exact text it is about by its digest;
- the commits, each naming its step and the results that allowed it;
- the results of the checks, each naming the exact files it is about.

At every stop the record is worked out again and compared, and so is the next action. A record that
differs is never repaired in silence, because either it or a source is wrong. Nothing here asks a
model. Not used by a session yet.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from facilitator.verify.verdict import State


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class Decision(_Part):
    """Something the owner decided. Only the owner's own command may add one."""

    about: str  # "charter", or the id of a step.
    digest: str  # Of the exact text that the owner saw.
    says: Literal["approve", "withdraw"]


class Result(_Part):
    """What the checks said about one exact set of files and one exact text of the step."""

    step: str
    text: str  # The digest of the step's text that the checks were written for.
    tree: str  # Git's name for the files that were checked.
    state: State
    checks: tuple[tuple[str, str], ...] = ()  # Each requirement or check, and its outcome.

    def name(self) -> str:
        return digest(self.model_dump_json())


@dataclass(frozen=True)
class Commit:
    name: str
    tree: str
    message: str


@dataclass(frozen=True)
class Sources:
    charter: str
    plan: Mapping[str, str]  # The text of each step by its id, in order.
    decisions: Sequence[Decision]  # In the order they were made.
    commits: Sequence[Commit]  # The oldest first.
    results: Mapping[str, Result]  # By the name each was stored under.


Status = Literal["waiting", "approved", "done", "unproven", "withdrawn"]


class StepRecord(_Part):
    id: str
    text: str  # Its digest.
    status: Status
    commit: str = ""
    result: str = ""


class Record(_Part):
    charter: str  # Its digest.
    charter_approved: bool
    steps: tuple[StepRecord, ...]
    finished: int  # Steps that are done or unproven.
    last_commit: str


def commit_message(goal: str, result: Result) -> str:
    """The message of a commit for a step, which `read_message` can take apart again."""
    return f"{goal}\n\nStep: {result.step}\nResult: {result.name()}"


def read_message(message: str) -> tuple[str, str] | None:
    """The step and the result that a commit names. Only the last lines count, not the goal."""
    found = re.search(r"(?:^|\n)Step: (.+)\nResult: ([0-9a-f]{16})\s*\Z", message)
    return (found[1], found[2]) if found else None


def _undone(message: str) -> str | None:
    if read_message(message):
        return None  # The goal of a step may say anything.
    found = re.search(r"^This reverts commit ([0-9a-f]{40})\.", message, re.MULTILINE)
    return found[1] if found else None


def derive(sources: Sources) -> tuple[Record, list[str]]:
    """The record as the sources have it, and where the sources contradict each other."""
    problems: list[str] = []
    latest: dict[str, Decision] = {}
    known = {"charter", *sources.plan}
    for decision in sources.decisions:
        if decision.about not in known:
            problems.append(f"the owner decided about {decision.about!r}, which is not in the plan")
        latest[decision.about] = decision

    def approved(about: str, text: str) -> bool:
        """Approving an older version does not count."""
        decision = latest.get(about)
        return bool(decision and decision.says == "approve" and decision.digest == digest(text))

    shown: dict[str, tuple[Commit, Result, str]] = {}
    names = {commit.name for commit in sources.commits}
    # From the last back, because undoing an undo brings the work back.
    undone: set[str] = set()
    for commit in reversed(sources.commits):
        if commit.name not in undone and (target := _undone(commit.message)):
            undone.add(target)
    allowed = {(d.about, d.digest) for d in sources.decisions if d.says == "approve"}
    for number, commit in enumerate(sources.commits):
        short = commit.name[:10]
        if target := _undone(commit.message):
            if target not in names:
                problems.append(f"commit {short} undoes {target[:10]}, which is not there")
            continue
        named = read_message(commit.message)
        if named is None:
            if number:  # The first commit is the starting point.
                problems.append(f"commit {short} does not say which step and result it is for")
            continue
        step, name = named
        result = sources.results.get(name)
        if step not in sources.plan:
            problems.append(f"commit {short} is for step {step!r}, which is not in the plan")
        elif result is None:
            problems.append(f"commit {short} names a check result that is not there")
        elif result.name() != name:
            problems.append(f"the check result of commit {short} was changed")
        elif result.step != step:
            problems.append(f"commit {short} is for {step}, but its check result is for another")
        elif result.tree != commit.tree:
            problems.append(f"the check result of commit {short} is about other files")
        elif result.state == "not_done":
            problems.append(f"commit {short} was made although the checks failed")
        elif (step, result.text) not in allowed:
            problems.append(f"commit {short} is for a version of {step} that was never approved")
        elif commit.name not in undone and result.text == digest(sources.plan[step]):
            # Work on an older text of the step shows nothing about the present one.
            if step in shown:
                problems.append(f"{step} was committed twice, last in {short}")
            shown[step] = (commit, result, name)

    steps = []
    for id, text in sources.plan.items():
        row = shown.get(id)
        last = latest.get(id)
        status: Status = "waiting"
        if last and last.says == "withdraw":
            status = "withdrawn"
        elif approved(id, text):
            status = "approved"
            if row:
                status = "done" if row[1].state == "done" else "unproven"
        place = {"commit": row[0].name, "result": row[2]} if row else {}
        steps.append(StepRecord(id=id, text=digest(text), status=status, **place))
    if not sources.commits:
        problems.append("there are no commits")
    record = Record(
        charter=digest(sources.charter),
        charter_approved=approved("charter", sources.charter),
        steps=tuple(steps),
        finished=sum(step.status in ("done", "unproven") for step in steps),
        last_commit=sources.commits[-1].name if sources.commits else "",
    )
    return record, problems


def next_action(record: Record) -> str:
    """What the record says comes next. Steps are done in order."""
    if not record.charter_approved:
        return "ask the owner about the charter"
    for step in record.steps:
        if step.status == "waiting":
            return f"ask the owner about {step.id}"
        if step.status == "approved":
            return f"work on {step.id}"
    return "finished"


def _differences(kept: Any, true: Any, place: str) -> Iterator[str]:
    if isinstance(kept, dict) and isinstance(true, dict):
        for key in sorted(kept.keys() | true.keys(), key=str):
            where = f"{place}, {key}" if place else str(key)
            if key not in true:
                yield f"{where}: in the record, but the sources do not have it"
            elif key not in kept:
                yield f"{where}: missing from the record"
            else:
                yield from _differences(kept[key], true[key], where)
    elif type(kept) is not type(true) or kept != true:
        yield f"{place}: the record says {kept!r}, the sources say {true!r}"


def check(stored: str, sources: Sources, action: str | None = None) -> list[str]:
    """Everything wrong with the stored record, its sources and the action about to be taken.

    It takes the record as text, exactly as stored. Any problem means stop and ask the owner.
    """
    true, problems = derive(sources)
    correct = true.model_dump(mode="json")
    try:
        kept = json.loads(stored)
    except ValueError:
        return [*problems, "the record cannot be read"]
    if isinstance(kept, dict) and isinstance(kept.get("steps"), list):
        ids = [step.get("id") if isinstance(step, dict) else step for step in kept["steps"]]
        if ids == [step.id for step in true.steps]:
            # The same steps, so each can be compared by name.
            kept = kept | {"steps": dict(zip(ids, kept["steps"], strict=True))}
            correct = correct | {"steps": {step["id"]: step for step in correct["steps"]}}
        else:
            problems.append(f"steps: the record has {ids}, the plan has {list(sources.plan)}")
            kept, correct = kept | {"steps": None}, correct | {"steps": None}
    problems += _differences(kept, correct, "")
    if action is not None and action != next_action(true):
        problems.append(f"next action: {action!r}, but the sources say {next_action(true)!r}")
    return problems
