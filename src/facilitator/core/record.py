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
model. `coordinator.py` follows it.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from facilitator.core.message import read
from facilitator.verify.step import Step, digest
from facilitator.verify.stop import OlderTests, Second, conclude
from facilitator.verify.verdict import Ran, State
from facilitator.workspace.snapshots import Snapshots


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


Says = Literal["approve", "withdraw", "keep", "remove", "accept", "retry"]

# Tries to mend one step before the owner is asked: after later work broke it, or because the owner
# asked for another try at an unproven one. Two steps can break each other forever.
MAX_TRIES = 2


class Decision(_Part):
    """Something the owner decided. Only the owner's own command may add one.

    - "approve" and "withdraw" are about a text: the charter, or a step.
    - "keep" and "remove" are about the code of a withdrawn step, and name its last commit. That is
      the removal itself, if git still finds some of the code after it.
    - "accept" is about a step that is still unproven at the end, and names the full pass that
      says so. "retry" names it too, and sends the step back to work. Of these two, the last one
      said about a full pass counts, and a retry never counts as accepting.
    """

    about: str  # "charter", the id of a step, or "plan" for all else that was signed.
    digest: str  # Of the exact text that the owner saw, or of the commit's name. Or the full pass.
    says: Says
    note: str = ""  # With "retry": what the owner wants the session to know.


class Tried(_Part):
    """One try that the owner asked for, and that gave nothing better. The tool writes this."""

    step: str
    digest: str  # The full pass that the owner's answer named.
    answer: int  # Which of the owner's answers "retry" about that full pass, counted from 1.


class Recheck(_Part):
    """One finished step, checked again with the same checks as when it was committed.

    The same goes for its second solutions and its older tests. Without them it is unproven.
    """

    step: str
    text: str
    ran: tuple[Ran, ...]
    second: Second | None = None
    older: OlderTests | None = None


class Result(_Part):
    """What was checked before a commit was made, about exactly the files in it.

    There is no field for the state. It is worked out from the evidence by the very function that
    the judge used, so the two cannot differ.
    """

    kind: Literal["work", "undo", "removal"] = "work"
    step: str
    text: str  # The digest of the step's text that the checks were written for.
    charter: str  # The digest of the charter whose rules were checked.
    rules_kept: bool
    tree: str  # Git's name for the files that were checked.
    ran: tuple[Ran, ...] = ()
    second: Second | None = None  # None: there was no second opinion, so it is not "done".
    older: OlderTests | None = None  # The same.
    undoes: str = ""  # The commit that an undo takes back.
    # The steps that stay after an undo or a removal, because either can break them.
    others: tuple[Recheck, ...] = ()

    def name(self) -> str:
        return digest(self.model_dump_json(exclude_none=True))


class FullPass(_Part):
    """Everything checked again on one commit: every step, its examples and the standing rules."""

    start: str  # Git's name for the files before any step. The rules are checked against them.
    commit: str
    tree: str
    charter: str
    rules_kept: bool
    tests: Literal["passed", "failed", "none"]  # The project's own. "none" if it has none.
    steps: tuple[Recheck, ...]
    after: str = ""  # The full pass on the same commit before this one. It gives their order.

    def name(self) -> str:
        return digest(self.model_dump_json(exclude_none=True))


@dataclass(frozen=True)
class Commit:
    name: str
    tree: str
    message: str
    # For an undo: the files that git gives for it, worked out apart from the commit.
    undo_tree: str = ""
    # For a removal: the lines of the step that are still there, also worked out by git.
    left: tuple[str, ...] = ()


@dataclass(frozen=True)
class Sources:
    charter: str
    plan: Mapping[str, Step]  # By id, in order.
    decisions: Sequence[Decision]  # In the order they were made.
    commits: Sequence[Commit]  # The oldest first.
    results: Mapping[str, Result]  # By the name each was stored under.
    passes: Mapping[str, FullPass] = field(default_factory=dict)  # The same.
    tries: Sequence[Tried] = ()
    # The changes to older tests that the owner allowed, by their digest.
    allowed_tests: Collection[str] = frozenset()
    # Steps that were signed once, and that the signed plan names as no longer in it. Their commits
    # stay in the record, and nothing is asked of them any more.
    left_out: Collection[str] = frozenset()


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
    "withdrawn, some code left",  # It was removed, and git still finds lines of it.
]


class StepRecord(_Part):
    id: str
    text: str  # Its digest.
    status: Status
    commit: str = ""
    result: str = ""
    left: tuple[str, ...] = ()  # Its lines that are still there after it was removed.
    accepted: bool = False  # The owner accepted it unproven, having seen this very full pass.
    tries_left: int = 0  # Or asked for another try, and this many are left.


class Record(_Part):
    charter: str  # Its digest.
    charter_approved: bool
    steps: tuple[StepRecord, ...]
    finished: int  # Steps that are done or unproven.
    last_commit: str
    rules_broken: bool  # In a full pass over the last commit.
    tests_broken: bool  # The project's own, in the same.
    full_pass: str  # The newest one that covers the last commit, or nothing.


def read_commits(snapshots: Snapshots, results: Mapping[str, Result]) -> list[Commit]:
    """The commits, with what git says about each undo and removal."""
    found: list[Commit] = []
    work: dict[str, list[str]] = {}
    for name, tree, message in snapshots.commits():
        result = results.get(read(message).result)
        undo, left = "", list[str]()
        if found and result:
            if result.kind == "undo":
                target = next((one for one in found if one.name == result.undoes), None)
                again = results.get(read(target.message).result) if target else None
                if again and again.kind == "undo":  # This one writes the step's lines again.
                    work.setdefault(result.step, []).append(name)
                undo = snapshots.undo_tree(result.undoes, found[-1].name) or ""
            elif result.kind == "removal":
                left = snapshots.left_of(work.get(result.step, []), name)
            else:
                work.setdefault(result.step, []).append(name)
        found.append(Commit(name, tree, message, undo, tuple(left)))
    return found


@dataclass(frozen=True)
class Row:
    """A commit whose result holds up."""

    at: int
    commit: Commit
    result: Result


def state_of(step: Step, one: Result | Recheck) -> State:
    return conclude(step, one.ran, one.second, one.older)


def _wrong(
    commit: Commit, last: Commit, sources: Sources, before: Collection[str], allowed: Any
) -> str:
    """What is wrong with a commit and its result, taken alone. `last` is the commit before it."""
    lines = read(commit.message)
    step, name = lines.step, lines.result
    if not name:
        return "does not say which step and result it is for"
    result = sources.results.get(name)
    if step not in sources.plan and step not in sources.left_out:
        return f"is for step {step!r}, which is not in the plan"
    if result is None:
        return "names a check result that is not there"
    if result.name() != name:
        return "has a check result that was changed"
    if result.step != step:
        return f"is for {step}, but its check result is for another step"
    if result.tree != commit.tree:
        return "has a check result about other files"
    if (step, "approve", result.text) not in allowed and result.kind == "work":
        return f"is for a version of {step} that was never approved"
    if ("charter", "approve", result.charter) not in allowed:
        return "was checked against a charter that was never approved"
    if result.older and set(result.older.allowed) - set(sources.allowed_tests):
        return "rests on a change to an older test that the owner did not allow"
    if (result.kind != "work" and (result.ran or result.second or result.older)) or (
        result.kind != "undo" and result.undoes
    ):
        return f"has a check result that does not fit its kind, {result.kind!r}"
    if result.kind == "work":
        if not result.rules_kept:
            return "was made although it breaks the charter"
        # The checks of an older text cannot be read any more, and show nothing about this one.
        now = sources.plan.get(step)
        if now and result.text == digest(now.text()) and state_of(now, result) == "not_done":
            return "was made although the checks or the older tests failed"
    if result.kind == "undo":
        if result.undoes not in before:
            return f"undoes {result.undoes[:10]}, which does not come before it"
        if not commit.undo_tree:
            return f"undoes {result.undoes[:10]}, and git cannot work out what that gives"
        if commit.undo_tree != commit.tree:
            return f"holds other files than undoing {result.undoes[:10]} gives"
    if result.kind == "removal":
        if not any(a == step and b == "remove" for a, b, _ in allowed):
            return f"removes {step}, which the owner did not decide"
        if commit.tree == last.tree:
            return f"says that it removes {step}, and changes no files"
    return ""


def _which(ran: Sequence[Ran]) -> list[Any]:
    return sorted(one.which for one in ran)


def _other_evidence(old: Result, new: Recheck) -> str:
    """What a recheck used that the commit's result does not have. Leaving it out is allowed,
    because evidence that is missing never counts as done."""
    if _which(new.ran) != _which(old.ran):
        return "checks"
    if new.second and (not old.second or new.second.made_with != old.second.made_with):
        return "second solutions"
    if new.older and (not old.older or new.older.tests != old.older.tests):
        return "older tests"
    return ""


@dataclass(frozen=True)
class _Seen:
    """Steps that were checked again at a commit."""

    at: int
    name: str  # Of the full pass, or nothing for the checks of an undo or a removal.
    charter: str
    rules_kept: bool
    steps: dict[str, Recheck]
    tests_failed: bool = False


def in_place(rows: Sequence[Row], ids: Collection[str]) -> dict[str, list[Row]]:
    """The commits whose code is in the files after the last of `rows`, for each step.

    A step whose code was removed has that removal as its only row.
    """
    # From the last back, because undoing an undo brings the work back.
    undone: set[str] = set()
    for row in reversed(rows):
        if row.commit.name not in undone and row.result.kind == "undo":
            undone.add(row.result.undoes)
    code: dict[str, list[Row]] = {id: [] for id in ids}
    for row in rows:
        if row.commit.name in undone or row.result.kind == "undo":
            continue
        mine = code[row.result.step]
        if row.result.kind == "removal" or (mine and mine[-1].result.kind == "removal"):
            mine.clear()
        mine.append(row)
    return code


def tree_before(sources: Sources, id: str) -> str:
    """Git's name for the files from before a step was built as its text is now.

    Mending the step is judged against these. Against the files just before the mending, most of its
    checks pass already, and a check that passes before the work shows nothing about it. Only call
    this if the sources do not contradict each other.
    """
    rows = [
        Row(at, commit, sources.results[read(commit.message).result])
        for at, commit in enumerate(sources.commits)
        if at
    ]
    text = digest(sources.plan[id].text())
    everything = {*sources.plan, *sources.left_out}
    first = next(row for row in in_place(rows, everything)[id] if row.result.text == text)
    return sources.commits[first.at - 1].tree


def in_order(passes: Mapping[str, FullPass], commit: str) -> tuple[list[str], str]:
    """The full passes on one commit, the oldest first, and what is wrong with their order."""
    here = {name: one.after for name, one in passes.items() if one.commit == commit}
    found: list[str] = []
    while following := [name for name, after in here.items() if after == (found or [""])[-1]]:
        if len(following) > 1:
            return found, f"{len(following)} full passes on {commit[:10]} claim the same place"
        found += following
    if len(found) < len(here):
        return found, f"a full pass on {commit[:10]} is gone, and a later one names it"
    return found, ""


def answers(sources: Sources, id: str, full_pass: str) -> list[Decision]:
    """What the owner said about a step that this full pass shows as unproven, in order."""
    return [
        one
        for one in sources.decisions
        if one.about == id and one.digest == full_pass and one.says in ("accept", "retry")
    ]


def retries(said: Sequence[Decision]) -> int:
    return sum(one.says == "retry" for one in said)


_WORST: tuple[State, ...] = ("done", "unproven", "not_done")


def derive(sources: Sources) -> tuple[Record, list[str]]:
    """The record as the sources have it, and where the sources contradict each other."""
    problems: list[str] = []
    charter = digest(sources.charter)
    everything = {*sources.plan, *sources.left_out}
    known = {"charter", "plan", *everything}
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

    texts = {id: digest(step.text()) for id, step in sources.plan.items()}

    good: list[Row] = []
    place: dict[str, int] = {}
    for at, commit in enumerate(sources.commits):
        if at:  # The first commit is the starting point.
            if wrong := _wrong(commit, sources.commits[at - 1], sources, place, allowed):
                problems.append(f"commit {commit.name[:10]} {wrong}")
            else:
                good.append(Row(at, commit, sources.results[read(commit.message).result]))
        place[commit.name] = at
    last = sources.commits[-1].name if sources.commits else ""
    if not last:
        problems.append("there are no commits")

    def withdrawn(id: str) -> bool:
        """A text that was changed after it was withdrawn is a new question for the owner."""
        said = latest.get(id)
        return bool(said and said.says == "withdraw" and said.digest == texts[id])

    def current(at: int) -> dict[str, Row]:
        """The row of each step whose present text was built, as it stood after a commit."""
        code = in_place([row for row in good if row.at <= at], everything)
        return {
            id: rows[-1]
            for id, rows in code.items()
            if id in texts
            if rows and rows[-1].result.kind == "work" and rows[-1].result.text == texts[id]
        }

    seen: list[_Seen] = []

    def look(at: int, what: str, name: str, one: FullPass | Result, steps: Any) -> None:
        """Take in some rechecks, if they hold up."""
        by_id = {step.step: step for step in steps}
        now = current(at)
        # A recheck about an older text has no meaning any more.
        for id, step in by_id.items():
            if id in now and step.text == texts[id]:
                if other := _other_evidence(now[id].result, step):
                    problems.append(f"{what} did not run the same {other} for {id}")
                    return
                if step.older and set(step.older.allowed) - set(sources.allowed_tests):
                    problems.append(f"{what} changed an older test that the owner did not allow")
                    return
        if len(by_id) != len(steps):
            problems.append(f"{what} has a step twice")
        elif ("charter", "approve", one.charter) not in allowed:
            problems.append(f"{what} used a charter that was never approved")
        else:
            failed = isinstance(one, FullPass) and one.tests == "failed"
            seen.append(_Seen(at, name, one.charter, one.rules_kept, by_id, failed))

    for row in good:
        if row.result.kind != "work":
            what = f"commit {row.commit.name[:10]}"
            look(row.at, what, "", row.result, row.result.others)
            for id in current(row.at):
                there = {one.step for one in row.result.others if one.text == texts[id]}
                if id not in there and not withdrawn(id):
                    problems.append(f"{what} did not check {id} again")
    for name, one in sources.passes.items():
        what = f"the full pass {name}"
        if one.name() != name:
            problems.append(f"{what} was changed")
        elif one.commit not in place or sources.commits[place[one.commit]].tree != one.tree:
            problems.append(f"{what} is about files that were never committed")
        elif one.start != sources.commits[0].tree:
            problems.append(f"{what} started from other files than the project did")
        else:
            look(place[one.commit], what, name, one, one.steps)

    for checked in dict.fromkeys(one.commit for one in sources.passes.values()):
        if wrong := in_order(sources.passes, checked)[1]:
            problems.append(wrong)

    def failed(id: str, one: _Seen) -> bool:
        step = one.steps.get(id)
        return bool(
            step and step.text == texts[id] and state_of(sources.plan[id], step) == "not_done"
        )

    code = in_place(good, everything)
    for id, rows in code.items():
        for old, new in pairwise(rows):
            # Between two commits of one version there may be one of another. That is no repeat.
            if id not in texts or {old.result.text, new.result.text} != {texts[id]}:
                continue
            between = [one for one in seen if old.at <= one.at < new.at]
            if any(not one.rules_kept or failed(id, one) for one in between):
                continue
            if not any((id, "retry", one.name) in allowed for one in between if one.name):
                problems.append(f"{id} was committed twice without a failed check between")
            elif state_of(sources.plan[id], new.result) != "done":
                problems.append(f"{id} was tried again and committed without being proven")
            elif new.commit.tree == sources.commits[new.at - 1].tree:
                problems.append(f"{id} was tried again and committed without a change")

    def standing(id: str, row: Row) -> Status:
        """What the newest evidence says. On the same files, the worst answer counts."""
        step = sources.plan[id]
        found = [(row.at, row.result.charter, state_of(step, row.result))]
        for one in seen:
            again = one.steps.get(id)
            if one.at >= row.at and again and again.text == texts[id]:
                found.append((one.at, one.charter, state_of(step, again)))
        newest = max(at for at, _, _ in found)
        states = [state for at, by, state in found if at == newest and by == charter]
        if not states:
            return "outdated"
        state = max(states, key=_WORST.index)
        return "failing" if state == "not_done" else state

    steps = []
    for id in sources.plan:
        now = code[id][-1] if code[id] else None
        status: Status = "waiting"
        if withdrawn(id):
            status = "withdrawn"
            removed = now is not None and now.result.kind == "removal"
            if now and (not removed or now.commit.left):
                answer = code_answer.get(id)
                if answer is None or answer.digest != digest(now.commit.name):
                    status = "withdrawn, some code left" if removed else "withdrawn, code undecided"
                elif answer.says == "remove":
                    status = "withdrawn, code to remove"
        else:
            # Work on an older text of the step shows nothing about the present one.
            if now and (now.result.kind == "removal" or now.result.text != texts[id]):
                now = None
            if approved(id, sources.plan[id].text()):
                status = standing(id, now) if now else "approved"
        steps.append(
            StepRecord(
                id=id,
                text=texts[id],
                status=status,
                commit=now.commit.name if now else "",
                result=now.result.name() if now else "",
                left=now.commit.left if now else (),
            )
        )

    final = [one for one in seen if one.at == len(sources.commits) - 1 and one.charter == charter]
    must = {(step.id, step.text) for step in steps if step.status in ("done", "unproven")}
    full = [
        one.name
        for one in final
        if one.name and one.rules_kept
        if must <= {(id, step.text) for id, step in one.steps.items()}
    ]
    rules_broken = any(not one.rules_kept for one in final)
    tests_broken = any(one.tests_failed for one in final)
    newest = [name for name in in_order(sources.passes, last)[0] if name in full]
    full_pass = newest[-1] if newest and not rules_broken and not tests_broken else ""

    def answered(step: StepRecord) -> StepRecord:
        """With what the owner last said about it being unproven, for exactly this full pass."""
        said = answers(sources, step.id, full_pass)
        if step.status != "unproven" or not full_pass or not said:
            return step
        if said[-1].says == "accept":
            return step.model_copy(update={"accepted": True})
        used = Tried(step=step.id, digest=full_pass, answer=retries(said))
        left = max(0, MAX_TRIES - list(sources.tries).count(used))
        return step.model_copy(update={"tries_left": left})

    record = Record(
        charter=charter,
        charter_approved=approved("charter", sources.charter),
        steps=tuple(map(answered, steps)),
        finished=len(must),
        last_commit=last,
        rules_broken=rules_broken,
        tests_broken=tests_broken,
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
    if id := first("withdrawn, some code left"):
        return f"ask the owner whether what is left of {id} may stay"
    if id := first("withdrawn, code to remove"):
        return f"remove the code of {id}"
    if first("outdated"):
        return CHECK_ALL
    if record.rules_broken:
        return "fix what breaks the charter"
    if id := first("failing"):
        return f"fix {id}"
    if record.tests_broken:
        return "ask the owner about the project's own tests, which fail"
    for step in record.steps:
        if step.status == "waiting":
            return f"ask the owner about {step.id}"
        if step.status == "approved":
            return f"work on {step.id}"
    if not record.full_pass:
        return CHECK_ALL
    for step in record.steps:
        if step.status == "unproven" and step.tries_left:
            return f"try again on {step.id}"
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

    It takes the record as text, exactly as stored. Any problem means stop and ask the owner. So
    does a crash in here: a source that nobody expected must never look like no problem.
    """
    try:
        return _check(stored, sources, action)
    except Exception as error:
        return [f"the check itself failed, so nothing is known: {type(error).__name__}: {error}"]


def _check(stored: str, sources: Sources, action: str | None) -> list[str]:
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
