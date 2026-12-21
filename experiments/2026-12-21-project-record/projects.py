"""Twelve projects with different histories, written before any score.

Each line is one event, and the project can stop after any of them. `text` and `charter` give a new
text, `yes` and `no` are the owner's decisions, and the others are commits.
"""

from __future__ import annotations

import copy
import hashlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from facilitator.core.record import Commit, Decision, Result, Sources, commit_message, digest

HISTORIES = {
    "plain": "yes A, done A, yes B, done B, yes C, done C",
    "all approved first": "yes A, yes B, yes C, yes D, done A, done B, done C, done D",
    "some unproven": "yes A, unproven A, yes B, done B, yes C, unproven C, yes D",
    "undone": "yes A, yes B, done A, done B, undo B, done B, yes C, done C",
    "undone and brought back": "yes A, done A, yes B, done B, undo B, redo B, yes C",
    "a step dropped": "yes A, yes B, yes C, done A, no B, done C, yes D, done D",
    "dropped after the work": "yes A, done A, yes B, done B, no A, yes C, done C",
    "a step changed early": "yes A, text B, yes B, text B, yes B, done A, done B, yes C",
    "a step changed after the work": "yes A, done A, yes B, done B, text A, yes A, done A, yes C",
    "the charter changed": "yes A, done A, charter, yes charter, yes B, done B, charter",
    "changed their mind": "yes A, no A, yes A, done A, yes B, no B, yes C, done C, yes B",
    "a late start": "text A, text B, charter, yes charter, yes A, text C, yes B, done A, "
    "unproven B",
}
# Only for finding faults in this code. It is never scored.
PRACTICE = {
    "practice": "yes A, done A, yes B, unproven B, undo B, redo B, text A, yes A, done A, no B, "
    "charter, yes charter, yes B, yes C, undo A, text D, yes D"
}
WORDS = {"A": "Read the input", "B": "Work out the totals", "C": "Write the report", "D": "Log it"}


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


def _apply(old: Sources, event: str, project: str, number: int) -> Sources:
    what, _, about = event.partition(" ")
    tree = _name(project, number, "files")
    if what == "charter":
        return replace(old, charter=f"{old.charter} Rule {number}: ask first.")
    if what == "text":
        return replace(old, plan=dict(old.plan) | {about: f"{old.plan[about]}, version {number}."})
    if what in ("yes", "no"):
        text = old.charter if about == "charter" else old.plan[about]
        says = Decision(
            about=about, digest=digest(text), says="approve" if what == "yes" else "withdraw"
        )
        return replace(old, decisions=[*old.decisions, says])
    results = dict(old.results)
    if what in ("done", "unproven"):
        result = Result(
            step=about, text=digest(old.plan[about]), tree=tree,
            state="done" if what == "done" else "unproven", checks=(("R1", "passed"),),
        )  # fmt: skip
        results[result.name()] = result
        message = commit_message(old.plan[about], result)
    else:
        # The last commit is the one to undo, or the undo itself.
        last = old.commits[-1].name
        message = f"{what} {about}\n\nThis reverts commit {last}."
    commit = Commit(_name(project, number), tree, message)
    return replace(old, commits=[*old.commits, commit], results=results)


class Ledger:
    """The true record, kept by hand of the events. It must not use `derive` or `next_action`."""

    def __init__(self, first: Sources) -> None:
        self.record: dict[str, Any] = {
            "charter": digest(first.charter), "charter_approved": True,
            "steps": [
                {"id": id, "text": digest(text), "status": "waiting", "commit": "", "result": ""}
                for id, text in first.plan.items()
            ],
            "finished": 0, "last_commit": first.commits[-1].name,
        }  # fmt: skip
        self._earlier: dict[str, dict[str, Any]] = {}  # What an undo took away.

    def apply(self, event: str, now: Sources) -> None:
        what, _, about = event.partition(" ")
        last = now.commits[-1]
        self.record["last_commit"] = last.name
        if what == "charter" or about == "charter":
            self.record |= {"charter": digest(now.charter), "charter_approved": what == "yes"}
            return
        step = next(step for step in self.record["steps"] if step["id"] == about)
        blank = {"commit": "", "result": ""}
        if what == "text":
            step.update(blank, text=digest(now.plan[about]), status="waiting")
        elif what == "no":
            step["status"] = "withdrawn"
        elif what == "yes":
            kept = now.results[step["result"]].state if step["result"] else "approved"
            step["status"] = kept
        elif what in ("done", "unproven"):
            step.update(status=what, commit=last.name, result=list(now.results)[-1])
        elif what == "undo":
            self._earlier[about] = dict(step)
            step.update(blank, status="approved")
        elif what == "redo":
            step.update(self._earlier[about])
        done = [step for step in self.record["steps"] if step["status"] in ("done", "unproven")]
        self.record["finished"] = len(done)

    def action(self) -> str:
        if not self.record["charter_approved"]:
            return "ask the owner about the charter"
        for step in self.record["steps"]:
            if step["status"] in ("waiting", "approved"):
                start = "work on" if step["status"] == "approved" else "ask the owner about"
                return f"{start} {step['id']}"
        return "finished"


def stops(histories: Mapping[str, str] = HISTORIES) -> Iterator[Stop]:
    for project, history in histories.items():
        charter = f"The charter of {project}."
        plan = {id: f"{text} ({project})" for id, text in WORDS.items()}
        start = Commit(_name(project), _name(project, "files"), "Starting point")
        signed = Decision(about="charter", digest=digest(charter), says="approve")
        now = Sources(charter, plan, [signed], [start], {})
        ledger = Ledger(now)
        before = [(now, copy.deepcopy(ledger.record))]
        for number, event in enumerate(history.split(", "), 1):
            now = _apply(now, event, project, number)
            ledger.apply(event, now)
            record = copy.deepcopy(ledger.record)
            yield Stop(project, number, now, record, ledger.action(), tuple(before))
            before.append((now, record))
