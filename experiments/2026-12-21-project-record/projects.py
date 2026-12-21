"""Twelve projects with different histories, written before any score. All of them end finished.

Each history is a list of events, and the project can stop after any of them:

- `text A` and `charter` give a new text.
- `yes`, `no`, `keep`, `drop` and `accept` are the owner's decisions.
- `done`, `unproven`, `undo`, `redo` and `remove` are commits, each with its check result.
- `pass` is a full pass. `-A` fails there, `?A` is unproven there, and `rules` breaks the charter.
"""

from __future__ import annotations

import copy
import hashlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from facilitator.core.record import (
    Commit,
    Decision,
    FullPass,
    Recheck,
    Result,
    Sources,
    commit_message,
    digest,
)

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


class Project:
    """Applies events to the sources, and keeps the true record beside them.

    The record must not come from `derive` or `next_action`, which are under test.
    """

    def __init__(self, name: str) -> None:
        self.name = name
        self.number = 0
        charter = f"The charter of {name}."
        plan = {id: f"{text} ({name})" for id, text in WORDS.items()}
        start = Commit(_name(name), _name(name, "files"), "Starting point")
        signed = Decision(about="charter", digest=digest(charter), says="approve")
        self.now = Sources(charter, plan, [signed], [start], {}, {})
        self.signed = True
        self.said = dict.fromkeys(plan, "nothing")
        self.code: dict[str, list[tuple[str, str, str]]] = {id: [] for id in plan}
        self.taken: dict[str, tuple[str, str, str]] = {}  # What an undo took away.
        # For each step: what the last check said, under which charter, and at which commit.
        self.shown: dict[str, tuple[str, str, str]] = {}
        self.accepted: dict[str, str] = {}  # The full pass that the owner saw.
        self.covered: tuple[str, str, frozenset[str]] | None = None  # By the last full pass.
        self.rules_broken = False

    def apply(self, event: str) -> None:
        self.number += 1
        what, _, about = event.partition(" ")
        if what == "charter":
            text = f"{self.now.charter} Rule {self.number}: ask first."
            self.now = replace(self.now, charter=text)
            self.signed, self.rules_broken = False, False
        elif what == "text":
            text = f"{self.now.plan[about]}, version {self.number}."
            self.now = replace(self.now, plan=dict(self.now.plan) | {about: text})
            self.said[about] = "nothing"
        elif what in SAYS:
            self._decide(what, about)
        elif what == "pass":
            self._pass(about.split())
        elif what in COMMITS:
            self._commit(what, about)
        else:
            raise ValueError(event)

    def _decide(self, what: str, about: str) -> None:
        now = self.now
        if what == "accept":
            assert self.covered
            subject = ""
            self.accepted[about] = self.covered[0]
        elif what in ("keep", "drop"):
            subject = self.code[about][-1][0]
            self.said[about] = what
        else:
            subject = now.charter if about == "charter" else now.plan[about]
            if about == "charter":
                self.signed = True
            else:
                self.said[about] = what
        said = Decision.model_validate(
            {
                "about": about,
                "digest": self.accepted[about] if what == "accept" else digest(subject),
                "says": SAYS[what],
            }
        )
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
        result = Result.model_validate(
            {
                "kind": kind, "step": about, "text": digest(now.plan[about]), "tree": tree,
                "charter": digest(now.charter), "state": state, "undoes": undoes,
                "checks": [["R1", "passed"]],
            }
        )  # fmt: skip
        message = commit_message(f"{what} {about}", result)
        commit = Commit(name, tree, message, tree if undoes else "")
        results = dict(now.results) | {result.name(): result}
        self.now = replace(now, commits=[*now.commits, commit], results=results)
        self.covered, self.rules_broken = None, False
        if kind == "work":
            self.code[about].append((name, result.name(), result.text))
            self.shown[about] = (state, digest(now.charter), name)
        elif what == "undo":
            self.taken[about] = self.code[about].pop()
        elif what == "redo":
            self.code[about].append(self.taken[about])
        else:
            self.code[about].clear()

    def _live(self) -> list[str]:
        """The steps that a full pass has to check."""
        return [
            id
            for id, rows in self.code.items()
            if rows and self.said[id] == "yes" and rows[-1][2] == digest(self.now.plan[id])
        ]

    def _pass(self, notes: list[str]) -> None:
        now, last, charter = self.now, self.now.commits[-1], digest(self.now.charter)
        steps = []
        for id in self._live():
            state = "not_done" if f"-{id}" in notes else "unproven" if f"?{id}" in notes else "done"
            step = {"step": id, "text": digest(now.plan[id]), "checks": state, "examples": "passed"}
            steps.append(Recheck.model_validate(step))
            before = self.shown[id]
            if before[1:] == (charter, last.name) and before[0] != "done" and state == "done":
                state = before[0]  # A better answer on the same files does not count.
            self.shown[id] = (state, charter, last.name)
        self.rules_broken = "rules" in notes
        one = FullPass(
            commit=last.name, tree=last.tree, charter=charter, rules_kept=not self.rules_broken,
            steps=tuple(steps),
        )  # fmt: skip
        self.now = replace(now, passes=dict(now.passes) | {one.name(): one})
        covers = frozenset() if self.rules_broken else frozenset(self._live())
        self.covered = None if self.rules_broken else (one.name(), charter, covers)

    def _accepted(self, id: str) -> bool:
        return self.covered is not None and self.covered[0] == self.accepted.get(id)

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
        steps, counted = [], set()
        for id, text in self.now.plan.items():
            status = self._status(id)
            if status in ("done", "unproven"):
                counted.add(id)
            code = self.code[id][-1] if self.code[id] else None
            if code and not status.startswith("withdrawn") and id not in self._live():
                code = None
            steps.append({
                "id": id, "text": digest(text), "status": status,
                "commit": code[0] if code else "", "result": code[1] if code else "",
                "accepted": status == "unproven" and self._accepted(id),
            })  # fmt: skip
        covered = self.covered
        fits = covered and covered[1] == digest(self.now.charter) and counted <= covered[2]
        return {
            "charter": digest(self.now.charter), "charter_approved": self.signed, "steps": steps,
            "finished": len(counted), "last_commit": self.now.commits[-1].name,
            "rules_broken": self.rules_broken, "full_pass": covered[0] if covered and fits else "",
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
