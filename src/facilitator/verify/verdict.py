"""Turns evidence into a verdict. Plain code decides, and the worker's claim is not evidence.

Checks written by a model can be wrong, so each one is also run on the code as it was before the
work. That needs no model, and settles two things:

- A check that something has not changed must pass there. If it does not, the check is wrong.
- A check of a change must not pass there, or its passing afterwards does not show any change.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from facilitator.verify.evidence import CheckResult
from facilitator.verify.step import Requirement

# "unproven" means nothing failed, but at least one requirement was never shown to be met.
State = Literal["done", "not_done", "unproven"]


@dataclass(frozen=True)
class Verdict:
    state: State
    reasons: tuple[str, ...]
    false_claim: bool  # The worker said it was finished and the evidence says otherwise.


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
