"""A change that is only the owner's to allow, shown in full, and what the owner said about it.

An answer covers exactly what was shown. It is kept in the project's history with the old text, so
that nothing that was allowed can be widened later, and nothing that was replaced gets lost.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from typing import Literal

from pydantic import BaseModel, ConfigDict


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Proposal(_Part):
    about: Literal["older test", "test settings", "dependency"]
    step: str
    name: str  # Such as "tests/test_shop.py::test_shipping", or "pygame".
    old: str = ""  # The source of the test as it was. Empty for a dependency.
    new: str = ""  # The source as it would be, or where a dependency is used. Empty: removed.

    def digest(self) -> str:
        return hashlib.sha256(self.model_dump_json().encode()).hexdigest()[:16]

    def asks(self) -> str:
        return f"{self.step} needs your answer about this {self.about}: {self.name}"


class Answered(_Part):
    """What the owner said about one proposal."""

    kind: Literal["answered"] = "answered"
    proposal: Proposal
    says: Literal["allow", "refuse"]


def latest(answers: Sequence[Answered]) -> list[Answered]:
    """The owner's last word on each proposal, in the order in which they gave it."""
    found: dict[str, Answered] = {}
    for one in answers:
        found.pop(one.proposal.digest(), None)
        found[one.proposal.digest()] = one
    return list(found.values())


# What the record has to know about: each changes what the project's older tests say.
ABOUT_TESTS = ("older test", "test settings")


def allowed(answers: Sequence[Answered], *about: str) -> list[Proposal]:
    return [
        one.proposal
        for one in latest(answers)
        if one.says == "allow" and one.proposal.about in about
    ]
