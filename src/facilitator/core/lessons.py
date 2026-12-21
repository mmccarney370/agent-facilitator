"""Keeps lessons by the mechanism of a mistake, and lets them spread only as they prove useful.

A lesson has three levels. The instance is what happened in one project. It is the evidence, it may
be private, and it never leaves that project. The mechanism is why it went wrong. The rule is what
to do about it, and is all that another project ever sees.

A lesson applies where a project has the same traits, whatever its field. On each step where it
applies, a coin decides whether it is used or held back, so that its effect can be measured. It
becomes global after it has measurably helped two projects in different fields, and is retired if
it has had a fair chance and shown nothing.

Each project is judged once, on its first steps of each kind. Looking again whenever a step is
added would give luck a new chance each time.
"""

from __future__ import annotations

import hashlib
import tomllib
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from math import comb
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Trait = Literal[
    "operating modes",
    "external services",
    "money",
    "personal data",
    "settings",
    "documents",
    "commands for people",
]
Status = Literal["on trial", "global", "retired"]

# Steps with the lesson and without it that decide for one project. Later ones do not count.
MIN_EACH = 10
# How likely the difference may be by chance alone.
MAX_CHANCE = 0.05
# Steps with and without, over all projects, after which a lesson with no effect is retired.
RETIRE_AFTER = 40


class Lesson(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    mechanism: str
    rule: str
    traits: tuple[Trait, ...] = Field(min_length=1)  # A project must have all of them.
    cwe: tuple[str, ...] = ()  # Names from the CWE catalogue, where one fits.
    detector: str | None = None  # In `verify.detectors`.
    home: str  # The project it comes from, by a name that may be published.


@dataclass(frozen=True)
class Trial:
    """One step on which the lesson applied."""

    lesson: str
    project: str
    field: str  # What the project is about, such as "games".
    used: bool
    mistake: bool  # Whether the mistake was made, as the owner or the project's tests judged it.


def load(path: Path) -> list[Lesson]:
    lessons = [Lesson.model_validate(row) for row in tomllib.loads(path.read_text())["lessons"]]
    if len({lesson.id for lesson in lessons}) != len(lessons):
        raise ValueError("two lessons have the same id")
    return lessons


def applies(lesson: Lesson, traits: Collection[Trait]) -> bool:
    return set(lesson.traits) <= set(traits)


def use(lesson: Lesson, project: str, step: str, status: Status) -> bool:
    """Whether to use the lesson on this step. The same step always gets the same answer."""
    if status != "on trial":
        return status == "global"
    coin = hashlib.sha256(f"{lesson.id}\0{project}\0{step}".encode()).digest()
    return coin[0] % 2 == 0


def chance(trials: Sequence[Trial]) -> float:
    """How often luck alone would make the lesson look at least this good (Fisher's exact test)."""
    used = [trial.mistake for trial in trials if trial.used]
    held = [trial.mistake for trial in trials if not trial.used]
    mistakes, total = sum(used) + sum(held), len(used) + len(held)
    ways = sum(
        comb(mistakes, k) * comb(total - mistakes, len(used) - k) for k in range(sum(used) + 1)
    )
    return ways / comb(total, len(used))


def _first(trials: Sequence[Trial]) -> list[Trial]:
    """The steps that count for one project, in the order they were recorded."""
    used = [trial for trial in trials if trial.used][:MIN_EACH]
    return used + [trial for trial in trials if not trial.used][:MIN_EACH]


def _sides(trials: Sequence[Trial]) -> int:
    used = sum(trial.used for trial in trials)
    return min(used, len(trials) - used)


def status(lesson: Lesson, trials: Sequence[Trial]) -> Status:
    mine = [trial for trial in trials if trial.lesson == lesson.id]
    helped = []
    for project in sorted({trial.project for trial in mine}):
        here = _first([trial for trial in mine if trial.project == project])
        if _sides(here) >= MIN_EACH and chance(here) <= MAX_CHANCE:
            helped.append(here[0].field)
    if len(set(helped)) >= 2:
        return "global"
    if not helped and _sides(mine) >= RETIRE_AFTER:
        return "retired"
    return "on trial"
