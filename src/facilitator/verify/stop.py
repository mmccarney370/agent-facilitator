"""Everything that the state of a step rests on, and the one rule that works it out.

The judge uses the rule at a stop, and the project's record uses it on what was kept. They must
never differ: a step that the judge held back must not count as done in the record. So whatever the
judge decides by has to be in here, and evidence that is missing never means "done".
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from facilitator.policy.proposal import Proposal
from facilitator.verify.step import Step, digest
from facilitator.verify.verdict import Ran, State, Verdict, settle


class _Part(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Second(_Part):
    """What the second solutions said, and which ones they were."""

    state: Literal["agrees", "differs", "no second opinion"]
    why: str = ""  # The case on which they differ, or why there is no opinion.
    solutions: tuple[str, ...] = ()  # The digest of each one that met the owner's examples.
    trials: tuple[str, ...] = ()  # Of each script that makes up cases.
    cases: int = 0  # Made up by each script.

    @property
    def holds(self) -> bool:
        """It takes two solutions that ran to agree, whatever the state says."""
        return self.state == "agrees" and len(self.solutions) >= 2 and bool(self.trials)

    @property
    def made_with(self) -> tuple[tuple[str, ...], tuple[str, ...], int]:
        return self.solutions, self.trials, self.cases


NO_TEST = "none of the project's older tests protects this step"


class OlderTests(_Part):
    """What the project's own tests said about the work, as they were before the step."""

    # "failed before": already without the work, so they say nothing. "none": there were none.
    state: Literal["passed", "failed", "failed before", "none"]
    why: str = ""  # The end of what a failing run printed.
    files: str = ""  # The digest of the tests that ran.
    changed: tuple[str, ...] = ()  # Those that the session changed or deleted.
    # The owner's answers that were used, by the digest of what they allowed. `files` stays the
    # tests as they were before.
    allowed: tuple[str, ...] = ()
    # Every test that passed before the step, by name. Each has to show that it passes again.
    names: tuple[str, ...] = ()
    # Those that now pass and now fail on the very same files. They show nothing either way.
    unreliable: tuple[str, ...] = ()
    # Those that pass with the project's own command and not on their own, so nobody runs them.
    unseen: tuple[str, ...] = ()

    @property
    def tests(self) -> tuple[str, tuple[str, ...]]:
        """What a full pass has to ask again. There, too, one may turn out to be unreliable."""
        return self.files, tuple(sorted({*self.names, *self.unreliable}))

    def told(self) -> str:
        """For the owner: how many tests protect the step, and which ones do not and why."""
        if self.state == "none":
            return "there were none before this step"
        count = len(self.names)
        found = f"{count} protect{'s' if count == 1 else ''} this step" if count else NO_TEST
        for names, what in (
            (self.unreliable, "unreliable, so they count neither way"),
            (self.unseen, "passed with your own command, but not with ours, so they do not count"),
        ):
            if names:
                found += f". {len(names)} {what}: {', '.join(names)}"
        return found

    @property
    def holds(self) -> bool:
        """That tests passed, without the name of a single one, shows nothing."""
        return self.state == "none" or (self.state == "passed" and bool(self.names))


@dataclass(frozen=True)
class Evidence:
    """What a state rests on besides the checks, with the texts to run it all again."""

    second: Second | None = None  # None: nobody asked.
    older: OlderTests | None = None
    texts: Mapping[str, str] = field(default_factory=dict)  # By digest.

    def named(self) -> set[str]:
        """The texts that have to be there."""
        found = {self.older.files} if self.older and self.older.files else set[str]()
        return found | {*self.second.solutions, *self.second.trials} if self.second else found


@dataclass(frozen=True)
class Judged(Verdict):
    """A verdict with everything that it rests on."""

    evidence: Evidence = field(default_factory=Evidence)
    # Older tests that fail only because the session changed what they expect. With these changes
    # they would pass, and only the owner can allow them.
    asks: tuple[Proposal, ...] = ()


# Compares a finished step with its second solutions and older tests once more. The folders are
# the files as they were when the step was committed, and as they are now.
Again = Callable[[Step, Evidence, Path, Path], Awaitable[Evidence]]


def conclude(
    step: Step, ran: Sequence[Ran], second: Second | None, older: OlderTests | None
) -> State:
    """The state of a step. Second solutions can hold work back, and never reject it."""
    if older is not None and older.state == "failed":
        return "not_done"
    state = settle(step, ran)
    if state != "done":
        return state
    tested = older is not None and older.holds
    return "done" if tested and second is not None and second.holds else "unproven"


def held_back(second: Second | None, older: OlderTests | None) -> list[str]:
    """What stands in the way of "done" besides the checks, in words."""
    found = []
    if older is None:
        found.append("nothing is known about the project's older tests")
    elif older.state == "failed":
        found.append(f"the project's older tests fail: {older.why}")
    elif older.state == "failed before":
        none = "" if older.names else ", so none of them protects it"
        found.append(f"the project's own tests failed before this step already{none}")
    elif older.state != "none" and not older.names:
        found.append(NO_TEST)
    if second is None:
        found.append("no second opinion was kept")
    elif second.state == "differs":
        found.append(second.why)
    elif not second.holds:
        found.append(f"no second opinion: {second.why}")
    return found


def checked(texts: Mapping[str, str]) -> Mapping[str, str]:
    for name, text in texts.items():
        if digest(text) != name:
            raise ValueError("a kept text does not have the name that it should")
    return texts
