"""Twelve projects with different histories, written before any score. All of them end finished.

Each history is a list of events, and the project can stop after any of them:

- `text A` and `charter` give a new text.
- `yes`, `no`, `keep`, `drop` and `accept` are the owner's decisions.
- `retry` asks for another try at an unproven step. `tried` is a try that gave nothing better.
- `done`, `unproven`, `undo`, `redo` and `remove` are commits, each with its check result.
- `pass` is a full pass. `-A` fails there, `?A` is unproven there, and `rules` breaks the charter.
"""

from __future__ import annotations

import copy
import hashlib
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cache
from typing import Any

from facilitator.core.message import Lines, write
from facilitator.core.record import Commit, Decision, FullPass, Recheck, Result, Sources, Tried
from facilitator.verify.step import Requirement, Step, digest
from facilitator.verify.stop import OlderTests, Second
from facilitator.verify.verdict import Ran

HISTORIES = {
    "plain": "yes A, done A, yes B, done B, text C, yes C, done C, no D, pass",
    "all approved first": "yes A, yes B, yes C, text D, yes D, done A, done B, done C, "
    "done D, pass",
    "some unproven": "yes A, unproven A, yes B, done B, yes C, unproven C, no D, pass ?A ?C, "
    "accept A, accept C",
    "undone": "yes A, yes B, done A, done B, undo B, done B, no C, no D, pass",
    "undone and brought back": "yes A, done A, yes B, done B, undo B, redo B, no C, no D, pass",
    "a step dropped": "yes A, yes B, yes C, done A, no B, done C, no D, pass",
    "dropped after the work": "yes A, done A, yes B, done B, no A, drop A, remove A, no C, no D, "
    "pass",
    "changed their mind": "yes A, no A, yes A, done A, yes B, done B, no B, keep B, no C, no D, "
    "pass",
    "a step changed early": "yes A, text B, yes B, text B, yes B, done A, done B, no C, no D, pass",
    "a step changed after the work": "yes A, done A, text A, yes A, done A, yes B, done B, no C, "
    "no D, pass",
    "the charter changed": "yes A, done A, charter, yes charter, pass, yes B, done B, no C, no D, "
    "pass",
    "broken by later work": "text A, yes A, yes B, no C, no D, done A, done B, pass -A, done A, "
    "pass",
}
# Only for finding faults in this code. It is never scored.
PRACTICE = {
    "practice": "yes A, done A, yes B, unproven B, undo B, redo B, text A, yes A, done A, charter, "
    "yes charter, pass -A ?B, done A, yes C, done C, no C, drop C, remove C, no D, pass rules ?B, "
    "done A, pass ?B, accept B, no B, keep B, text D, yes D, done D, pass"
}
WORDS = {"A": "Read the input", "B": "Work out the totals", "C": "Write the report", "D": "Log it"}
SAYS = {"yes": "approve", "no": "withdraw", "keep": "keep", "drop": "remove", "accept": "accept"}
SAYS["retry"] = "retry"
EXAMPLE = "assert True"  # Every requirement has the same one.
COMMITS = ("done", "unproven", "undo", "redo", "remove")


@dataclass(frozen=True)
class Stop:
    project: str
    number: int
    sources: Sources
    record: dict[str, Any]  # Kept up to date event by event, without the code under test.
    action: str
    # Everything that was ever true of this project, for errors that use an older version.
    before: tuple[tuple[Sources, dict[str, Any]], ...] = field(default=(), repr=False)


def _name(*parts: object) -> str:
    return hashlib.sha256(repr(parts).encode()).hexdigest()[:40]


def a_step(id: str, goal: str) -> Step:
    return Step(goal, (Requirement("R1", goal, example=EXAMPLE),), id=id)


def ran(state: str) -> tuple[Ran, ...]:
    """The owner's example and a model's check, ending as they do for this state."""
    owner = "failed" if state == "not_done" else "passed"
    model = "failed" if state == "unproven" else "passed"
    base = {"requirement": "R1", "before": "failed"}
    return (
        Ran.model_validate(base | {"check": digest(EXAMPLE), "source": "owner", "after": owner}),
        Ran.model_validate(base | {"check": "b" * 16, "source": "model", "after": model}),
        Ran.model_validate(
            base | {"check": "c" * 16, "source": "model", "group": 1, "after": "passed"}
        ),
    )


# Set by a test. "opinion": the checks all pass, and an unproven step was held back by the second
# solutions only. A failing one fails the older tests.
SHOWN_BY = {"now": "checks"}


def evidence(state: str) -> dict[str, Any]:
    """Everything that a state rests on. Second solutions and older tests came on 22 December 2026,
    after this experiment was scored."""
    by_opinion = SHOWN_BY["now"] == "opinion"
    differs, broke = by_opinion and state == "unproven", by_opinion and state == "not_done"
    second = Second(
        state="differs" if differs else "agrees", why="f(1)" if differs else "",
        solutions=("d" * 16, "e" * 16), trials=("f" * 16,), cases=300,
    )  # fmt: skip
    older = OlderTests(
        state="failed" if broke else "passed", files="a" * 16, names=("t",)
    )  # fmt: skip
    return {"ran": ran("done" if by_opinion else state), "second": second, "older": older}


def message(goal: str, result: Result) -> str:
    return write(goal, Lines(result.step, result.name(), "c" * 64))


@cache
def _text(step: Step) -> str:
    """The digest of a step's text. A step never changes, so it is worked out once."""
    return digest(step.text())


class Project:
    """Applies events to the sources, and keeps the true record beside them.

    The record must not come from `derive` or `next_action`, which are under test.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self.number = 0
        charter = f"The charter of {name}."
        plan = {id: a_step(id, f"{text} ({name})") for id, text in WORDS.items()}
        start = Commit(_name(name), _name(name, "files"), "Starting point")
        signed = Decision(about="charter", digest=digest(charter), says="approve")
        self.now = Sources(charter, plan, [signed], [start], {}, {})
        self.signed = True
        self.said = dict.fromkeys(plan, "nothing")
        self.code: dict[str, list[tuple[str, str, str]]] = {id: [] for id in plan}
        self.removed: dict[str, tuple[str, str]] = {}
        self.taken: dict[str, tuple[str, str, str]] = {}  # What an undo took away.
        # For each step: what the last check said, under which charter, and at which commit.
        self.shown: dict[str, tuple[str, str, str]] = {}
        # What the owner said about each unproven step, for each full pass that they saw.
        self.answers: dict[tuple[str, str], list[str]] = {}
        self.tried: Counter[tuple[str, str, int]] = Counter()
        # Each full pass on the last commit, the oldest first: its name, charter and steps.
        self.here: list[tuple[str, str, frozenset[str]]] = []
        self.rules_broken = False
        self.passed: dict[str, str] = {}  # The newest full pass on each commit.

    def branch(self) -> Project:
        """A copy that can go another way. The sources are replaced and never changed."""
        other = copy.copy(self)
        for name, value in vars(self).items():
            if isinstance(value, dict | list):
                setattr(other, name, copy.copy(value))
        other.code = {id: list(rows) for id, rows in self.code.items()}
        other.answers = {at: list(said) for at, said in self.answers.items()}
        return other

    @property
    def covered(self) -> tuple[str, str, frozenset[str]] | None:
        """The full pass that counts, by the owner's rule of 22 December 2026.

        The newest one that checked every step that is done or unproven, on these files and under
        this charter. An older one counts too, unless any found a failure. Before that rule, only
        the newest pass was looked at here.
        """
        counted = {id for id in self.now.plan if self._status(id) in ("done", "unproven")}
        charter = digest(self.now.charter)
        fits = [one for one in self.here if one[1] == charter and counted <= one[2]]
        return fits[-1] if fits and not self.rules_broken else None

    def apply(self, event: str) -> None:
        self.number += 1
        what, _, about = event.partition(" ")
        if what == "charter":
            charter = f"{self.now.charter} Rule {self.number}: ask first."
            self.now = replace(self.now, charter=charter)
            self.signed, self.rules_broken = False, False
        elif what == "text":
            text = a_step(about, f"{self.now.plan[about].goal}, version {self.number}.")
            self.now = replace(self.now, plan=dict(self.now.plan) | {about: text})
            self.said[about] = "nothing"
        elif what in SAYS:
            self._decide(what, about)
        elif what == "pass":
            self._pass(about.split())
        elif what == "tried":
            assert self.covered
            seen = self.covered[0]
            answer = self.answers[about, seen].count("retry")
            self.tried[about, seen, answer] += 1
            tried = Tried(step=about, digest=seen, answer=answer)
            self.now = replace(self.now, tries=[*self.now.tries, tried])
        elif what in COMMITS:
            self._commit(what, about)
        else:
            raise ValueError(event)

    def _decide(self, what: str, about: str) -> None:
        now = self.now
        if what in ("accept", "retry"):
            assert self.covered
            subject = ""
            self.answers.setdefault((about, self.covered[0]), []).append(what)
        elif what in ("keep", "drop"):
            subject = self.code[about][-1][0]
            self.said[about] = what
        else:
            subject = now.charter if about == "charter" else now.plan[about].text()
            if about == "charter":
                self.signed = True
            else:
                self.said[about] = what
        seen = digest(subject)
        if what in ("accept", "retry") and self.covered:
            seen = self.covered[0]
        said = Decision.model_validate({"about": about, "digest": seen, "says": SAYS[what]})
        self.now = replace(now, decisions=[*now.decisions, said])

    def _commit(self, what: str, about: str) -> None:
        now, name = self.now, _name(self.name, self.number)
        tree = _name(self.name, self.number, "files")
        state = "unproven" if what == "unproven" else "done"
        kind = {"undo": "undo", "redo": "undo", "remove": "removal"}.get(what, "work")
        undoes = ""
        if what == "undo":
            undoes = self.code[about][-1][0]
        elif what == "redo":
            undoes = now.commits[-1].name
        charter = digest(now.charter)
        if what == "undo":
            self.taken[about] = self.code[about].pop()
        elif what == "redo":
            self.code[about].append(self.taken[about])
        elif what == "remove":
            self.code[about].clear()
        others = []
        if kind != "work":  # What stays is checked again, and ends as it did before.
            for id in self._live():
                self.shown[id] = (self.shown[id][0], charter, name)
                text = _text(now.plan[id])
                others.append(Recheck(step=id, text=text, **evidence(self.shown[id][0])))
        result = Result.model_validate(
            {
                "kind": kind, "step": about, "text": _text(now.plan[about]), "tree": tree,
                "charter": charter, "rules_kept": True, "undoes": undoes, "others": others,
            }
            | (evidence(state) if kind == "work" else {})
        )  # fmt: skip
        commit = Commit(name, tree, message(f"{what} {about}", result), tree if undoes else "")
        results = dict(now.results) | {result.name(): result}
        self.now = replace(now, commits=[*now.commits, commit], results=results)
        self.here, self.rules_broken = [], False
        if kind == "work":
            self.code[about].append((name, result.name(), result.text))
            self.shown[about] = (state, charter, name)
            self.removed.pop(about, None)
        elif what == "remove":
            self.removed[about] = (name, result.name())

    def _live(self) -> list[str]:
        """The steps that a full pass has to check."""
        return [
            id
            for id, rows in self.code.items()
            if rows and self.said[id] == "yes" and rows[-1][2] == _text(self.now.plan[id])
        ]

    def _pass(self, notes: list[str]) -> None:
        now, last, charter = self.now, self.now.commits[-1], digest(self.now.charter)
        steps: list[Recheck] = []
        for id in self._live():
            state = "not_done" if f"-{id}" in notes else "unproven" if f"?{id}" in notes else "done"
            text = _text(now.plan[id])
            steps.append(Recheck(step=id, text=text, **evidence(state)))
            before = self.shown[id]
            if before[1:] == (charter, last.name) and before[0] != "done" and state == "done":
                state = before[0]  # A better answer on the same files does not count.
            self.shown[id] = (state, charter, last.name)
        broken = "rules" in notes
        self.rules_broken |= broken  # A second pass on the same files cannot wipe that out.
        one = FullPass(
            start=now.commits[0].tree,
            commit=last.name, tree=last.tree, charter=charter, rules_kept=not broken,
            tests="passed",
            steps=tuple(steps),
            after=self.passed.get(last.name, ""),
        )  # fmt: skip
        self.passed[last.name] = one.name()
        self.now = replace(now, passes=dict(now.passes) | {one.name(): one})
        self.here.append((one.name(), charter, frozenset(self._live())))

    def _accepted(self, id: str) -> bool:
        said = self.answers.get((id, self.covered[0])) if self.covered else None
        return said is not None and said[-1] == "accept"

    def _left(self, id: str) -> int:
        """Tries that the owner's last answer still allows. One answer allows two."""
        said = self.answers.get((id, self.covered[0])) if self.covered else None
        if not said or not self.covered or said[-1] != "retry":
            return 0
        return max(0, 2 - self.tried[id, self.covered[0], said.count("retry")])

    def _status(self, id: str) -> str:
        said = self.said[id]
        if said == "nothing":
            return "waiting"
        if said != "yes":
            if not self.code[id] or said == "keep":
                return "withdrawn"
            return "withdrawn, code undecided" if said == "no" else "withdrawn, code to remove"
        if id not in self._live():
            return "approved"
        state, charter, _ = self.shown[id]
        if charter != digest(self.now.charter):
            return "outdated"
        return "failing" if state == "not_done" else state

    def record(self) -> dict[str, Any]:
        steps: list[dict[str, Any]] = []
        counted = 0
        for id, step in self.now.plan.items():
            status = self._status(id)
            if status in ("done", "unproven"):
                counted += 1
            code: Any = self.code[id][-1] if self.code[id] else self.removed.get(id)
            if code and not status.startswith("withdrawn") and id not in self._live():
                code = None
            steps.append({
                "id": id, "text": _text(step), "status": status,
                "commit": code[0] if code else "", "result": code[1] if code else "",
                "left": [], "accepted": status == "unproven" and self._accepted(id),
                "tries_left": 0,
            })  # fmt: skip
        covered = self.covered
        for one in steps:
            if one["status"] == "unproven" and covered:
                one["tries_left"] = self._left(one["id"])
        return {
            "charter": digest(self.now.charter), "charter_approved": self.signed, "steps": steps,
            "finished": counted, "last_commit": self.now.commits[-1].name,
            "rules_broken": self.rules_broken, "tests_broken": False,
            "full_pass": covered[0] if covered else "",
        }  # fmt: skip

    def action(self) -> str:
        again = "check everything on the last commit"
        states = {id: self._status(id) for id in self.now.plan}
        if not self.signed:
            return "ask the owner about the charter"
        for id, state in states.items():
            if state.endswith("undecided"):
                return f"ask the owner whether to keep the code of {id}"
        for id, state in states.items():
            if state.endswith("to remove"):
                return f"remove the code of {id}"
        if "outdated" in states.values():
            return again
        if self.rules_broken:
            return "fix what breaks the charter"
        for id, state in states.items():
            if state == "failing":
                return f"fix {id}"
        for id, state in states.items():
            if state in ("waiting", "approved"):
                return f"{'ask the owner about' if state == 'waiting' else 'work on'} {id}"
        if not self.record()["full_pass"]:
            return again
        for id, state in states.items():
            if state == "unproven" and self._left(id):
                return f"try again on {id}"
            if state == "unproven" and not self._accepted(id):
                return f"ask the owner whether to accept {id} unproven"
        return "finished"


def stops(histories: Mapping[str, str] = HISTORIES) -> Iterator[Stop]:
    for name, history in histories.items():
        project = Project(name)
        before = [(project.now, project.record())]
        for event in history.split(", "):
            project.apply(event)
            record = copy.deepcopy(project.record())
            yield Stop(name, project.number, project.now, record, project.action(), tuple(before))
            before.append((project.now, record))
