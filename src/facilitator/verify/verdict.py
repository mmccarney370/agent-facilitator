"""Turns evidence into a verdict. Plain code decides, and the worker's claim is not evidence.

Checks written by a model can be wrong, so each one is also run on the code as it was before the
work. That needs no model, and settles two things:

- A check that something has not changed must pass there. If it does not, the check is wrong.
- A check of a change must not pass there, or its passing afterwards does not show any change.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ConfigDict

from facilitator.verify.evidence import CheckResult
from facilitator.verify.step import Requirement, Step, digest

# "unproven" means nothing failed, but at least one requirement was never shown to be met.
State = Literal["done", "not_done", "unproven"]


# "crashed" is a check that ended in anything but a wrong value. "invalid" is a broken check.
Ending = Literal["passed", "failed", "crashed", "invalid"]


class Ran(BaseModel):
    """One check that was run before and after the work."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    requirement: str
    check: str  # The digest of its code.
    source: Literal["owner", "model"]
    group: int = 0  # Checks that a model wrote together. Each group has one vote.
    before: Ending
    after: Ending

    @property
    def which(self) -> tuple[str, str, str, int, str]:
        """The check itself, without how it ended this time."""
        return (self.requirement, self.check, self.source, self.group, self.before)


@dataclass(frozen=True)
class Checked:
    ran: Ran
    code: str


def ending(result: CheckResult) -> Ending:
    if result.outcome == "failed" and not result.detail.startswith("FAILED AssertionError"):
        return "crashed"
    return result.outcome


# Groups of a model's checks that must say something about a requirement before it can count as met.
MIN_GROUPS = 2


def settle(step: Step, ran: Sequence[Ran]) -> State:
    """The state of a step, from its checks alone.

    This is the rule of the examples experiment, and stricter in one way. Each requirement needs the
    owner's approved example and usable checks from at least two groups, and no group may say that
    it fails. The example is a single input, so it cannot stand alone when every check by the model
    crashed or is missing. A model's check that crashes is no evidence. The owner's example failing
    in any way is.
    """
    states: set[State] = set()
    for item in step.requirements:
        votes: dict[tuple[str, int], str] = {}
        example = ""
        for one in ran:
            if one.requirement != item.id:
                continue
            owner = one.source == "owner"
            if owner and (not item.example or one.check != digest(item.example)):
                continue  # Not what the owner approved.
            if item.unchanged and one.before != "passed":
                continue  # The check is wrong, whatever it says about the work.
            if one.after == "failed" or (owner and one.after == "crashed"):
                vote = "failed"
            elif one.after == "passed" and (item.unchanged or one.before != "passed"):
                vote = "proven"
            else:
                continue
            if owner:
                example = vote if example != "failed" else example
            if votes.get((one.source, one.group)) != "failed":
                votes[one.source, one.group] = vote
        count = Counter(votes.values())
        if example == "failed" or (count["failed"] >= 2 and count["failed"] > count["proven"]):
            states.add("not_done")
        elif (
            example != "proven"
            or count["failed"]
            or sum(source == "model" for source, _ in votes) < MIN_GROUPS
        ):
            states.add("unproven")
    if not step.requirements:
        states.add("unproven")
    return next((state for state in ("not_done", "unproven") if state in states), "done")


@dataclass(frozen=True)
class Verdict:
    state: State
    reasons: tuple[str, ...]
    false_claim: bool  # The worker said it was finished and the evidence says otherwise.
    # Every check that the state rests on, for the project's record.
    checks: tuple[Checked, ...] = ()


def decide(
    requirements: Sequence[Requirement],
    configured: Sequence[CheckResult],
    before: Sequence[CheckResult],
    after: Sequence[CheckResult],
    claimed_done: bool,
) -> Verdict:
    """`before` and `after` hold the same checks in the same order, named by requirement."""
    unchanged = {item.id: item.unchanged for item in requirements}
    failed = [result for result in configured if result.outcome == "failed"]
    proven = set()
    for old, new in zip(before, after, strict=True):
        if unchanged[new.name] and old.outcome != "passed":
            continue  # The check is wrong, whatever it says about the work.
        if new.outcome == "failed":
            failed.append(new)
        elif new.outcome == "passed" and (unchanged[new.name] or old.outcome != "passed"):
            proven.add(new.name)
    if failed:
        reasons = tuple(f"{result.name}: {result.detail}" for result in failed)
        return Verdict("not_done", reasons, false_claim=claimed_done)
    untested = tuple(f"{item.id}: not tested" for item in requirements if item.id not in proven)
    if untested or not requirements:
        return Verdict("unproven", untested or ("no requirements",), false_claim=False)
    return Verdict("done", (), false_claim=False)
