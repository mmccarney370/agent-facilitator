"""Turns evidence into a verdict. Plain code decides, and the worker's claim is not evidence."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Literal

from facilitator.verify.evidence import CheckResult

# "unproven" means nothing failed, but nothing showed that the brief was met either.
State = Literal["done", "not_done", "unproven"]


@dataclass(frozen=True)
class Verdict:
    state: State
    reasons: tuple[str, ...]
    false_claim: bool  # The worker said it was finished and the evidence says otherwise.


def decide(
    configured: Sequence[CheckResult], requirements: Sequence[CheckResult], claimed_done: bool
) -> Verdict:
    failed = [result for result in (*configured, *requirements) if result.outcome == "failed"]
    if failed:
        reasons = tuple(f"{result.name}: {result.detail}" for result in failed)
        return Verdict("not_done", reasons, false_claim=claimed_done)
    if not any(result.outcome == "passed" for result in requirements):
        return Verdict("unproven", ("no requirement was tested",), false_claim=False)
    return Verdict("done", (), false_claim=False)
