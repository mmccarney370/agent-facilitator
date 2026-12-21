"""The project's record, and the check that it is still true.

The record says where the project stands: what the owner approved, which steps are done, and which
commit and check results show it. Every field can be worked out again from sources that are kept
apart from it:

- the charter and the plan, as files;
- the owner's decisions, each naming the exact text it is about by its digest;
- the commits, each naming the result that allowed it;
- the results of the checks, each naming the exact files, text and charter it is about.

That the record matches its sources is not enough. Evidence is about one set of files, so later work
can break an earlier step. "Finished" needs one full pass over the last commit. Until evidence can
be followed by function, any later commit makes that necessary again.

At every stop the record is worked out again and compared, and so is the next action. A record that
differs is never repaired in silence, because either it or a source is wrong. Nothing here asks a
model. Not used by a session yet.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from facilitator.verify.verdict import State
from facilitator.workspace.snapshots import Snapshots


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


Says = Literal["approve", "withdraw", "keep", "remove", "accept"]


class Decision(_Part):
    """Something the owner decided. Only the owner's own command may add one.

    - "approve" and "withdraw" are about a text: the charter, or a step.
    - "keep" and "remove" are about the code of a withdrawn step, and name its last commit.
    - "accept" is about a step that is still unproven at the end, and names the full pass that
      says so.
    """

    about: str  # "charter", or the id of a step.
    digest: str  # Of the exact text that the owner saw, or of the commit's name. Or the full pass.
    says: Says


class Result(_Part):
    """What the checks said before a commit was made, about exactly the files in it."""

    kind: Literal["work", "undo", "removal"] = "work"
    step: str
    text: str  # The digest of the step's text that the checks were written for.
    charter: str  # The digest of the charter whose rules were checked.
    tree: str  # Git's name for the files that were checked.
    state: State
    undoes: str = ""  # The commit that an undo takes back.
    checks: tuple[tuple[str, str], ...] = ()  # Each requirement or check, and its outcome.

    def name(self) -> str:
        return digest(self.model_dump_json())


class Recheck(_Part):
    """One step in a full pass."""

    step: str
    text: str
    checks: State
    examples: Literal["passed", "failed", "none"]  # The ones that the owner approved.

    @property
    def state(self) -> State:
        if self.checks == "not_done" or self.examples == "failed":
            return "not_done"
        return "done" if self.checks == "done" and self.examples == "passed" else "unproven"


class FullPass(_Part):
    """Everything checked again on one commit: every step, its examples and the standing rules."""

    commit: str
    tree: str
    charter: str
    rules_kept: bool
    steps: tuple[Recheck, ...]

    def name(self) -> str:
        return digest(self.model_dump_json())


@dataclass(frozen=True)
class Commit:
    name: str
    tree: str
    message: str
    # For an undo: the files that git gives for it, worked out apart from the commit.
    undo_tree: str = ""


@dataclass(frozen=True)
class Sources:
    charter: str
    plan: Mapping[str, str]  # The text of each step by its id, in order.
    decisions: Sequence[Decision]  # In the order they were made.
    commits: Sequence[Commit]  # The oldest first.
    results: Mapping[str, Result]  # By the name each was stored under.
    passes: Mapping[str, FullPass] = field(default_factory=dict)  # The same.


Status = Literal[
    "waiting",  # For the owner to approve this version.
    "approved",
    "done",
    "unproven",
    "failing",  # It was committed, and a later check of it failed.
    "outdated",  # It was only checked under an older charter.
    "withdrawn",  # And none of its code is left, or the owner chose to keep it.
    "withdrawn, code undecided",
    "withdrawn, code to remove",
]


class StepRecord(_Part):
    id: str
    text: str  # Its digest.
    status: Status
    commit: str = ""
    result: str = ""
    accepted: bool = False  # The owner accepted it unproven, having seen this very full pass.


class Record(_Part):
    charter: str  # Its digest.
    charter_approved: bool
    steps: tuple[StepRecord, ...]
    finished: int  # Steps that are done or unproven.
    last_commit: str
    rules_broken: bool  # In a full pass over the last commit.
    full_pass: str  # The one that covers the last commit, or nothing.


def commit_message(goal: str, result: Result) -> str:
    """The message of a commit, which `read_message` can take apart again."""
    return f"{goal}\n\nStep: {result.step}\nResult: {result.name()}"


def read_message(message: str) -> tuple[str, str] | None:
    """The step and the result that a commit names. Only the last lines count, not the goal."""
    found = re.search(r"(?:^|\n)Step: (.+)\nResult: ([0-9a-f]{16})\s*\Z", message)
    return (found[1], found[2]) if found else None


def read_commits(snapshots: Snapshots, results: Mapping[str, Result]) -> list[Commit]:
    found: list[Commit] = []
    for name, tree, message in snapshots.commits():
        named = read_message(message)
        result = results.get(named[1]) if named else None
        undo = ""
        if found and result and result.kind == "undo":
            undo = snapshots.undo_tree(result.undoes, found[-1].name) or ""
        found.append(Commit(name, tree, message, undo))
    return found


@dataclass(frozen=True)
class _Row:
    """A commit whose result holds up."""

    at: int
    commit: Commit
    result: Result


def _wrong(commit: Commit, sources: Sources, before: Collection[str], allowed: Any) -> str:
    """What is wrong with a commit and its result, taken alone."""
    named = read_message(commit.message)
    if named is None:
        return "does not say which step and result it is for"
    step, name = named
    result = sources.results.get(name)
    if step not in sources.plan:
        return f"is for step {step!r}, which is not in the plan"
    if result is None:
        return "names a check result that is not there"
    if result.name() != name:
        return "has a check result that was changed"
    if result.step != step:
        return f"is for {step}, but its check result is for another step"
    if result.tree != commit.tree:
        return "has a check result about other files"
    if result.state == "not_done":
        return "was made although the checks failed"
    if (step, "approve", result.text) not in allowed:
        return f"is for a version of {step} that was never approved"
    if ("charter", "approve", result.charter) not in allowed:
        return "was checked against a charter that was never approved"
    if result.kind == "undo":
        if result.undoes not in before:
            return f"undoes {result.undoes[:10]}, which does not come before it"
        if not commit.undo_tree:
            return f"undoes {result.undoes[:10]}, and git cannot work out what that gives"
        if commit.undo_tree != commit.tree:
            return f"holds other files than undoing {result.undoes[:10]} gives"
    if result.kind == "removal" and not any(a == step and b == "remove" for a, b, _ in allowed):
        return f"removes {step}, which the owner did not decide"
    return ""


_WORST: tuple[State, ...] = ("done", "unproven", "not_done")


def derive(sources: Sources) -> tuple[Record, list[str]]:
    """The record as the sources have it, and where the sources contradict each other."""
    problems: list[str] = []
    charter = digest(sources.charter)
    known = {"charter", *sources.plan}
    # The last word on each text, and on the code of each withdrawn step since it was withdrawn.
    latest: dict[str, Decision] = {}
    code_answer: dict[str, Decision] = {}
    for decision in sources.decisions:
        about = decision.about
        if about not in known:
            problems.append(f"the owner decided about {about!r}, which is not in the plan")
        if decision.says in ("approve", "withdraw"):
            latest[about] = decision
            code_answer.pop(about, None)
        elif decision.says in ("keep", "remove"):
            code_answer[about] = decision
    allowed = {(one.about, one.says, one.digest) for one in sources.decisions}

    def approved(about: str, text: str) -> bool:
        """Approving an older version does not count."""
        decision = latest.get(about)
        return bool(decision and decision.says == "approve" and decision.digest == digest(text))

    good: list[_Row] = []
    place: dict[str, int] = {}
    for at, commit in enumerate(sources.commits):
        if at:  # The first commit is the starting point.
            if wrong := _wrong(commit, sources, place, allowed):
                problems.append(f"commit {commit.name[:10]} {wrong}")
            elif named := read_message(commit.message):
                good.append(_Row(at, commit, sources.results[named[1]]))
        place[commit.name] = at
    last = sources.commits[-1].name if sources.commits else ""
    if not last:
        problems.append("there are no commits")

    passes: list[tuple[int, FullPass]] = []
    for name, one in sources.passes.items():
        ids = [step.step for step in one.steps]
        if one.name() != name:
            problems.append(f"the full pass {name} was changed")
        elif one.commit not in place or sources.commits[place[one.commit]].tree != one.tree:
            problems.append(f"the full pass {name} is about files that were never committed")
        elif len(ids) != len(set(ids)):
            problems.append(f"the full pass {name} has a step twice")
        elif ("charter", "approve", one.charter) not in allowed:
            problems.append(f"the full pass {name} used a charter that was never approved")
        else:
            passes.append((place[one.commit], one))

    # From the last back, because undoing an undo brings the work back.
    undone: set[str] = set()
    for row in reversed(good):
        if row.commit.name not in undone and row.result.kind == "undo":
            undone.add(row.result.undoes)
    # Every commit whose code for a step is still in, on any version of its text.
    code: dict[str, list[_Row]] = {id: [] for id in sources.plan}
    for row in good:
        mine = code[row.result.step]
        if row.commit.name in undone or row.result.kind == "undo":
            continue
        if row.result.kind == "removal":
            mine.clear()
            continue
        old = next((one for one in reversed(mine) if one.result.text == row.result.text), None)
        if old and not any(
            old.at <= at < row.at
            and (
                not one.rules_kept
                or any(s.step == row.result.step and s.state == "not_done" for s in one.steps)
            )
            for at, one in passes
        ):
            problems.append(f"{row.result.step} was committed twice without a failed check between")
        mine.append(row)

    def standing(row: _Row) -> Status:
        """What the newest evidence says. On the same files, the worst answer counts."""
        found = [(row.at, row.result.charter, row.result.state)]
        for at, one in passes:
            for step in one.steps:
                same = (step.step, step.text) == (row.result.step, row.result.text)
                if at >= row.at and same:
                    found.append((at, one.charter, step.state))
        newest = max(at for at, _, _ in found)
        states = [state for at, by, state in found if at == newest and by == charter]
        if not states:
            return "outdated"
        state = max(states, key=_WORST.index)
        return "failing" if state == "not_done" else state

    steps = []
    for id, text in sources.plan.items():
        said = latest.get(id)
        rows = code[id]
        # Work on an older text of the step shows nothing about the present one.
        now = rows[-1] if rows and rows[-1].result.text == digest(text) else None
        status: Status = "waiting"
        # A text that was changed after it was withdrawn is a new question for the owner.
        if said and said.says == "withdraw" and said.digest == digest(text):
            status, now = "withdrawn", rows[-1] if rows else None
            if now:
                answer = code_answer.get(id)
                if answer is None or answer.digest != digest(now.commit.name):
                    status = "withdrawn, code undecided"
                elif answer.says == "remove":
                    status = "withdrawn, code to remove"
        elif approved(id, text):
            status = standing(now) if now else "approved"
        steps.append(
            StepRecord(
                id=id,
                text=digest(text),
                status=status,
                commit=now.commit.name if now else "",
                result=now.result.name() if now else "",
            )
        )

    final = [one for _, one in passes if one.commit == last and one.charter == charter]
    must = {(step.id, step.text) for step in steps if step.status in ("done", "unproven")}
    full = [
        one.name()
        for one in final
        if one.rules_kept and must <= {(step.step, step.text) for step in one.steps}
    ]
    rules_broken = any(not one.rules_kept for one in final)
    full_pass = min(full) if full and not rules_broken else ""
    record = Record(
        charter=charter,
        charter_approved=approved("charter", sources.charter),
        steps=tuple(
            step.model_copy(update={"accepted": True})
            if step.status == "unproven" and full_pass and (step.id, "accept", full_pass) in allowed
            else step
            for step in steps
        ),
        finished=len(must),
        last_commit=last,
        rules_broken=rules_broken,
        full_pass=full_pass,
    )
    return record, problems


CHECK_ALL = "check everything on the last commit"


def next_action(record: Record) -> str:
    """What the record says comes next. Steps are done in order."""
    if not record.charter_approved:
        return "ask the owner about the charter"

    def first(status: Status) -> str:
        return next((step.id for step in record.steps if step.status == status), "")

    if id := first("withdrawn, code undecided"):
        return f"ask the owner whether to keep the code of {id}"
    if id := first("withdrawn, code to remove"):
        return f"remove the code of {id}"
    if first("outdated"):
        return CHECK_ALL
    if record.rules_broken:
        return "fix what breaks the charter"
    if id := first("failing"):
        return f"fix {id}"
    for step in record.steps:
        if step.status == "waiting":
            return f"ask the owner about {step.id}"
        if step.status == "approved":
            return f"work on {step.id}"
    if not record.full_pass:
        return CHECK_ALL
    for step in record.steps:
        if step.status == "unproven" and not step.accepted:
            return f"ask the owner whether to accept {step.id} unproven"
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
